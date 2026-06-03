import asyncio
import os
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from collections import defaultdict, deque
#from plyer import notification

# Try to import helper functions from Un_ping.py
try:
    from Un_ping import load_hosts_from_csv, ping_host_capture, append_result_to_csv
except Exception as e:
    load_hosts_from_csv = ping_host_capture = append_result_to_csv = None
    IMPORT_ERROR = e
else:
    IMPORT_ERROR = None

# Try to import helper functions from Un_echo.py
try:
    from Un_echo import dicom_echo
except Exception as e:
    dicom_echo = None
    IMPORT_ERROR_ECHO = e
else:
    IMPORT_ERROR_ECHO = None

# Try to import notification helper from send_mail.py
try:
    from send_mail import send_notification
except Exception as e:
    send_notification = None
    IMPORT_ERROR_MAIL = e
else:
    IMPORT_ERROR_MAIL = None

DEFAULT_HOSTS = os.path.join(os.path.dirname(__file__), "hosts.csv")
DEFAULT_RESULTS = os.path.join(os.path.dirname(__file__), "ping_results.csv")

class StatusGUI(tk.Tk):

    # Función de inicialización de la clase StatusGUI, que configura la ventana principal, los controles, el treeview para mostrar hosts y estados, y el área de log. También carga los hosts desde el CSV al iniciar.
    def __init__(self):
        super().__init__()
        self.title("Monitor de hosts - Un_ping")
        self.geometry("900x520")
        self.hosts_csv = DEFAULT_HOSTS
        self.results_csv = DEFAULT_RESULTS
        self._stop = threading.Event()
        self._monitoring = False # flag para controlar el estado del monitor automático
        self._items = {}  # map (name,ip) -> tree item id
        self._host_status = {}  # map (name,ip) -> last status for change detection
        self._host_data = {}  # map (name,ip) -> {"ae_title": ..., "port": ...}
        self._connection_history = defaultdict(lambda: deque(maxlen=20))  # Almacenar últimas 20 conexiones por host

        # Top controls
        top = ttk.Frame(self)
        top.pack(fill="x", padx=6, pady=6)

        ttk.Label(top, text="Hosts:").pack(side="left")
        self.hosts_lbl = ttk.Label(top, text=os.path.basename(self.hosts_csv))
        self.hosts_lbl.pack(side="left", padx=(4,10))
        ttk.Button(top, text="Abrir CSV...", command=self.choose_hosts).pack(side="left", padx=2)
        ttk.Button(top, text="Cargar hosts", command=self.load_hosts).pack(side="left", padx=2)

        ttk.Label(top, text="Intervalo (min):").pack(side="left", padx=(10,2))
        self.interval_var = tk.IntVar(value=10)
        ttk.Entry(top, width=5, textvariable=self.interval_var).pack(side="left")

        self.btn_monitor = ttk.Button(top, text="Iniciar monitor", command=self.toggle_monitor)
        self.btn_monitor.pack(side="left", padx=(10,2))

        ttk.Button(top, text="Ping seleccionados", command=self.ping_selected).pack(side="right", padx=2)
        ttk.Button(top, text="Ping todos", command=self.ping_all).pack(side="right", padx=2)
        ttk.Button(top, text="Ver historial", command=self.show_history_chart).pack(side="right", padx=2)

        # Treeview for status
        cols = ("name", "ip", "ae_title", "port", "status", "echo_status", "last_checked", "loss_pct", "rtt_ms")
        self.tree = ttk.Treeview(self, columns=cols, show="headings")
        self.tree.pack(fill="both", expand=True, padx=6, pady=(0,6))
        headings = {
            "name": "Nombre",
            "ip": "IP/Host",
            "ae_title": "AE Title",
            "port": "Puerto",
            "status": "Estado",
            "echo_status": "Echo DICOM",
            "last_checked": "Última verificación",
            "loss_pct": "Pérdida (%)",
            "rtt_ms": "RTT avg (ms)",
        }
        for c in cols:
            self.tree.heading(c, text=headings[c])
            width = 200 if c in ("name", "ip", "ae_title") else 120
            self.tree.column(c, width=width, anchor="w")

        # Conditional formatting: tags for status coloring
        # UP -> green, DOWN -> red, DEGRADED -> orange, default/unknown -> black
        self.tree.tag_configure("UP", foreground="green")
        self.tree.tag_configure("DOWN", foreground="red")
        self.tree.tag_configure("DEGRADED", foreground="orange")
        self.tree.tag_configure("UNKNOWN", foreground="black")

        # Bottom log
        bottom = ttk.Frame(self)
        bottom.pack(fill="x", padx=6, pady=(0,6))
        ttk.Label(bottom, text="Log:").pack(anchor="w")
        self.log = tk.Text(bottom, height=6, state="disabled", wrap="word")
        self.log.pack(fill="x")

        if IMPORT_ERROR:
            messagebox.showerror("Import error", f"No se pudo importar Un_ping.py:\n{IMPORT_ERROR}")
        else:
            self.load_hosts()

    # Funciones para elegir CSV, cargar hosts, iniciar pings, actualizar GUI y log
    def choose_hosts(self):
        p = filedialog.askopenfilename(title="Seleccionar hosts CSV", filetypes=[("CSV","*.csv"),("All","*.*")])
        if p:
            self.hosts_csv = p
            self.hosts_lbl.config(text=os.path.basename(p))
            self.load_hosts()

    # Carga hosts desde CSV usando la función importada, y los muestra en el treeview
    def load_hosts(self):
        if not load_hosts_from_csv:
            self.log_line("Función load_hosts_from_csv no disponible.")
            return
        try:
            # Cargar hosts desde CSV usando la función importada. Se espera un diccionario con clave el nombre del host y valor otro diccionario con campos "ip", "ae_title" y "port".
            hosts = load_hosts_from_csv(self.hosts_csv)
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo cargar hosts:\n{e}")
            
            hosts = {}
        self.tree.delete(*self.tree.get_children())
        self._items.clear()
        self._host_data.clear()
        for name, host_data in hosts.items():
            ip = host_data["ip"]
            ae_title = host_data["ae_title"]
            port = host_data["port"]
            item = self.tree.insert("", "end", values=(name, ip, ae_title, port, "—", "", "—", "", ""))
            
            # Guardar referencia del item y datos DICOM para uso posterior
            self._items[(name, ip)] = item
            self._host_data[(name, ip)] = {"ae_title": ae_title, "port": port}
        self.log_line(f"Hosts cargados: {len(self._items)}")

    # Función para hacer ping a todos o seleccionados, usando ping_host_capture importada, y luego guardar resultados con append_result_to_csv
    def ping_all(self):
        targets = list(self._items.keys())
        if not targets:
            messagebox.showinfo("Info", "No hay hosts cargados.")
            return
        self._start_thread(targets)

    # Función para hacer ping a los hosts seleccionados en el treeview
    def ping_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Info", "Seleccione al menos un host.")
            return
        targets = []
        for item in sel:
            vals = self.tree.item(item, "values")
            if len(vals) >= 2:
                targets.append((vals[0], vals[1]))
        if targets:
            self._start_thread(targets)

    # Función para iniciar un hilo que ejecute los pings a los hosts dados, y luego actualice la GUI y guarde resultados en CSV
    def _start_thread(self, targets):
        
        
        ### append_result_to_csv 
        if not ping_host_capture or not append_result_to_csv:
            self.log_line("Funciones de ping/CSV no disponibles.")
            return
        self._stop.clear()
        t = threading.Thread(target=self._run_pings_once, args=(targets,), daemon=True)
        t.start()

    # Función que ejecuta los pings a los hosts dados, actualiza la GUI con resultados y guarda en CSV. Corre en un hilo separado para no bloquear la interfaz.
    def _run_pings_once(self, targets):
        for name, ip in targets:
            if self._stop.is_set():
                break
            self.log_line(f"Pinging {name} ({ip}) …")
            try:
                # Get DICOM parameters if available
                key = (name, ip)
                host_data = self._host_data.get(key, {})
                ae_title = host_data.get("ae_title")
                port = host_data.get("port")
                
                # Call ping with optional DICOM parameters
                res = ping_host_capture(ip, count=2, ae_title=ae_title, port=port)
            except Exception as e:
                self.log_line(f"Error ping {ip}: {e}")
                res = {"timestamp": "", "host": ip, "returncode": 1}
            self._apply_result(name, ip, res)
            # save to results CSV
            try:
                res["host_name"] = name
                res["host"] = f"{name} ({ip})"
                append_result_to_csv(res, self.results_csv)
            except Exception as e:
                self.log_line(f"Error guardando CSV: {e}")

        self.log_line("Operación de ping finalizada.")

    # Función para interpretar el resultado del ping y actualizar la fila correspondiente en el treeview con el estado, timestamp, pérdida y RTT. Corre en el hilo de la interfaz usando after para evitar problemas de concurrencia.
    def _apply_result(self, name, ip, res):
        # Determine status string from result fields
        rc = res.get("returncode", 1)
        loss = res.get("packet_loss_percent")
        rtt = res.get("rtt_avg_ms")
        ts = res.get("timestamp") or time.strftime("%Y-%m-%d %H:%M:%S")
        if rc == 0 and (loss is None or loss == 0):
            status = "UP"
        elif rc == 0 and (loss and loss > 0):
            status = "DEGRADED"
        else:
            status = "DOWN"
        # Get ae_title and port
        key = (name, ip)
        host_data = self._host_data.get(key, {})
        ae_title = host_data.get("ae_title", "")
        port = host_data.get("port", "")
        echo_status = res.get("dicom_echo_status", "")
        # Update treeview in main thread
        self.after(0, self._update_row, name, ip, ae_title, port, status, echo_status, ts, loss, rtt)

    # Función para actualizar o insertar una fila en el treeview con el estado del host, aplicando un tag para colorear el texto según el estado (UP=verde, DOWN=rojo, DEGRADED=naranja, UNKNOWN
    def _update_row(self, name, ip, ae_title, port, status, echo_status, ts, loss, rtt):
        key = (name, ip)
        item = self._items.get(key)
        tag = status if status in ("UP", "DOWN", "DEGRADED") else "UNKNOWN"
        
        # Get previous status to detect changes
        prev_status = self._host_status.get(key)
        self._host_status[key] = status

        # Guardar en historial de conexiones
        self._connection_history[key].append(status)

        # Send email only when the state really changes from UP to DOWN or DOWN to UP.
        if (
            prev_status in ("UP", "DOWN")
            and status in ("UP", "DOWN")
            and prev_status != status
            and send_notification is not None
        ):
            threading.Thread(
                target=lambda: self._send_change_notification(name, ip, status),
                daemon=True,
            ).start()
        
        if not item:
            # New host — insert with tag (for colored status)
            item = self.tree.insert("", "end",
                                    values=(name, ip, ae_title, port, status, echo_status, ts, str(loss or ""), str(rtt or "")),
                                    tags=(tag,))
            self._items[key] = item
        else:
            # Update existing row and apply tag
            self.tree.item(item, values=(name, ip, ae_title, port, status, echo_status, ts, str(loss or ""), str(rtt or "")),
                           tags=(tag,))
        self.log_line(f"{name} ({ip}) -> {status}  echo_status={echo_status} loss={loss} rtt={rtt}")

    # Función para enviar notificación por email cuando un host cambia de estado, ejecutada en un hilo separado para no bloquear la interfaz. Usa la función send_notification importada, y maneja excepciones para evitar que errores en el envío afecten al monitor.
    def _send_change_notification(self, name, ip, status):
        try:
            asyncio.run(send_notification(name, status, ip))
        except Exception as exc:
            self.log_line(f"Error enviando notificación por email: {exc}")

    # Función para iniciar/detener el monitor automático, que ejecuta pings a intervalos regulares en un hilo separado
    def toggle_monitor(self):
        if self._monitoring:
            # stop monitoring
            self._monitoring = False
            self._stop.set()
            self.btn_monitor.config(text="Iniciar monitor")
            self.log_line("Monitor detenido.")
        else:
            # start monitoring thread
            try:
                interval = max(1, int(self.interval_var.get()))
            except Exception:
                interval = 10
                self.interval_var.set(interval)
            self._monitoring = True
            self._stop.clear()
            self.btn_monitor.config(text="Detener monitor")
            t = threading.Thread(target=self._monitor_loop, args=(interval,), daemon=True)
            t.start()
            self.log_line(f"Iniciando monitor (intervalo {interval}s)")
    
    # Función que corre en un hilo separado para ejecutar pings a todos los hosts a intervalos regulares, hasta que se indique que se detenga. Usa un bucle con sleep para esperar entre ejecuciones, y verifica periódicamente si se ha solicitado detener el monitor para salir rápidamente.
    def _monitor_loop(self, interval):
        while not self._stop.is_set():
            targets = list(self._items.keys())
            if targets:
                self._run_pings_once(targets)
            # sleep in small increments to be responsive to stop
            for _ in range(int(interval)):
                if self._stop.is_set():
                    break
                time.sleep(60)
        # ensure button text updated in main thread
        self.after(0, lambda: self.btn_monitor.config(text="Iniciar monitor"))
        self._monitoring = False

    # Función para agregar una línea al log con timestamp, ejecutada en el hilo de la interfaz usando after para evitar problemas de concurrencia
    def log_line(self, msg):
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        self.after(0, self._append_log, f"[{ts}] {msg}")

    # Función para mostrar gráfica horizontal con el historial de conexiones
    def show_history_chart(self):
        if not self._connection_history or all(len(h) == 0 for h in self._connection_history.values()):
            messagebox.showinfo("Info", "No hay datos de historial. Ejecute pings primero.")
            return
        
        # Crear ventana nueva
        window = tk.Toplevel(self)
        window.title("Historial de conexiones")
        window.geometry("1000x500")
        
        # Crear figura de matplotlib
        fig, ax = plt.subplots(figsize=(10, 5), dpi=100)
        
        # Preparar datos para la gráfica
        hosts_names = []
        y_pos = 0
        
        for (name, ip), history in sorted(self._connection_history.items()):
            if len(history) == 0:
                continue
            
            host_label = f"{name} ({ip})"
            hosts_names.append(host_label)
            
            # Crear barras coloreadas para cada conexión en el historial
            for i, status in enumerate(history):
                color = 'green' if status == 'UP' else 'red' if status == 'DOWN' else 'orange'
                ax.barh(y_pos, 1, left=i, height=0.8, color=color, edgecolor='black', linewidth=0.5)
            
            # Agregar etiqueta del host
            ax.text(-0.5, y_pos, host_label, va='center', ha='right', fontsize=9)
            y_pos += 1
        
        # Configurar ejes
        ax.set_ylim(-0.5, y_pos - 0.5)
        ax.set_xlim(-1, 20)
        ax.set_xlabel('Último ping →', fontsize=10)
        ax.set_xticks(range(0, 21, 5))
        ax.set_yticks([])
        ax.invert_yaxis()
        ax.set_title('Historial de últimas 20 conexiones\n(Verde=UP, Rojo=DOWN, Naranja=DEGRADED)', fontsize=12, fontweight='bold')
        ax.grid(axis='x', alpha=0.3)
        
        # Incrustar la figura en tkinter
        canvas = FigureCanvasTkAgg(fig, master=window)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=10)
        
        # Agregar leyenda
        from matplotlib.patches import Patch
        legend_elements = [
            Patch(facecolor='green', edgecolor='black', label='UP (Conectado)'),
            Patch(facecolor='red', edgecolor='black', label='DOWN (Desconectado)'),
            Patch(facecolor='orange', edgecolor='black', label='DEGRADED (Degradado)')
        ]
        ax.legend(handles=legend_elements, loc='lower right', fontsize=9)
        
        fig.tight_layout()

    # Función para agregar texto al widget de log, asegurando que se ejecute en el hilo de la interfaz y que el widget se mantenga en modo "disabled" para evitar edición por parte del usuario
    def _append_log(self, msg):
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

if __name__ == "__main__":
    app = StatusGUI()
    app.mainloop()