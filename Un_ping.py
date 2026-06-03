import os                       # filesystem utilities
import platform                 # detect OS (Windows vs Unix)
import csv                      # read/write CSV files
import subprocess               # run external 'ping' command and capture output
import datetime                 # timestamps for results
import re                       # regular expressions to parse ping output
from pynetdicom import AE 

def load_hosts_from_csv(path=None):
    """
    
    Carga una asignación de nombre descriptivo a IP/host con AE_title y puerto opcionales desde CSV.
    Si la ruta es None, busca 'hosts.csv' junto a este script.
    Admite archivos CSV con encabezados (nombre, IP, ae_title, puerto) o archivos CSV simples.
    
    Devuelve un diccionario: { "nombre-descriptivo": {"ip": "x.x.x.x", "ae_title": "...", "port": "..."}, ... }
    """

    # Si no se proporciona una ruta, busca 'hosts.csv' junto a este script
    if path is None:
        try:
            base = os.path.dirname(__file__)   # directory of this script
        except NameError:
            base = os.getcwd()                 # fallback when __file__ isn't defined
        path = os.path.join(base, "hosts.csv")

    # If the CSV doesn't exist, print a message and return a small default set
    if not os.path.exists(path):
        print(f"CSV not found at {path}, using default hosts.")
        return {
            "local-server": {"ip": "10.2.10.35", "ae_title": "", "port": ""},
            "router": {"ip": "192.168.1.1", "ae_title": "", "port": ""},
            "google-dns": {"ip": "8.8.8.8", "ae_title": "", "port": ""}
        }


    # Initialize an empty dict to hold the hosts
    hosts = {}
    # Open the CSV and try using csv.DictReader (handles header rows)
    with open(path, newline='', encoding='utf-8') as f:
        # First try to read with DictReader to see if headers are present
        reader = csv.DictReader(f)
        # If headers include 'name' and ('ip' or 'host'), use those fields
        if reader.fieldnames and ('name' in reader.fieldnames and ('ip' in reader.fieldnames or 'host' in reader.fieldnames)):
            # Read each row as a dict and extract fields, allowing for either 'ip' or 'host' as the IP field, and optional 'ae_title' and 'port'
            for row in reader:
                ip = row.get('ip') or row.get('host')  # accept either 'ip' or 'host' header
                name = row.get('name') or ip
                ae_title = row.get('ae_title', '').strip()
                port = row.get('port', '').strip()
                if ip:
                    hosts[name.strip()] = {
                        "ip": ip.strip(),
                        "ae_title": ae_title,
                        "port": port
                    }
        else:
            # Fallback: treat file as plain multi-column CSV (name, ip, ae_title, port)
            f.seek(0)
            simple = csv.reader(f)
            for row in simple:
                if len(row) >= 2:
                    name = row[0].strip()
                    ip = row[1].strip()
                    ae_title = row[2].strip() if len(row) >= 3 else ""
                    port = row[3].strip() if len(row) >= 4 else ""
                    hosts[name] = {
                        "ip": ip,
                        "ae_title": ae_title,
                        "port": port
                    }
    return hosts

def ping_host_capture(target_host, count=4, timeout=None, ae_title=None, port=None):
    """
    Run the system 'ping' command and parse its output.
    Optionally run DICOM echo if ae_title and port are provided.
    Returns a dict with timestamp, host, returncode and (when available)
    parsed packet and rtt statistics.

    - target_host: IP or hostname to ping
    - count: number of echo requests to send (mapped to -n on Windows, -c on Unix)
    - timeout: subprocess timeout in seconds (optional)
    - ae_title: AE Title for DICOM echo (optional)
    - port: Port for DICOM echo (optional)
    """
    sysname = platform.system().lower()

    # Determine the correct ping flag for count based on OS
    param = '-n' if sysname == 'windows' else '-c'     # correct ping flag per OS
    # Build the ping command arguments
    args = ["ping", param, str(count), target_host]
    # On Windows, you might want to add '-w' for timeout in milliseconds, but it applies per ping, not overall.

    try:
        # Run ping and capture stdout. text=True returns string output.
        completed = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        out = completed.stdout or ""
        rc = completed.returncode
    except Exception as e:
        # On error (e.g., command not found or timeout) capture the exception text
        out = str(e)
        rc = 1

    # Default result fields; other fields will be added if parsing succeeds
    result = {
        "timestamp": datetime.datetime.now().isoformat(),
        "host": target_host,
        # packet/rtt fields commented-out earlier are added later if found
        "returncode": rc,
        # raw output omitted here to keep CSV small, but could be included
    }

    # Parse common ping output formats for Windows and Unix-like systems
    if sysname == "windows":
        # Example Windows summary:
        #   Packets: Sent = 4, Received = 4, Lost = 0 (0% loss),
        m_sent = re.search(r"Sent = (\d+)", out)
        m_recv = re.search(r"Received = (\d+)", out)
        m_loss = re.search(r"\((\d+)% loss\)", out)
        if m_sent:
            result["packets_sent"] = int(m_sent.group(1))
        if m_recv:
            result["packets_received"] = int(m_recv.group(1))
        if m_loss:
            result["packet_loss_percent"] = int(m_loss.group(1))

        # RTT line example:
        #   Minimum = 0ms, Maximum = 0ms, Average = 0ms
        m_rtt = re.search(r"Minimum = (\d+)ms,\s*Maximum = (\d+)ms,\s*Average = (\d+)ms", out)
        if m_rtt:
            result["rtt_min_ms"] = float(m_rtt.group(1))
            result["rtt_max_ms"] = float(m_rtt.group(2))
            result["rtt_avg_ms"] = float(m_rtt.group(3))
    else:
        # Example Unix summary:
        #   4 packets transmitted, 4 received, 0% packet loss
        m_packets = re.search(r"(\d+)\s+packets transmitted,\s*(\d+)\s+.*received,\s*(\d+)%\s*packet loss", out)
        if m_packets:
            result["packets_sent"] = int(m_packets.group(1))
            result["packets_received"] = int(m_packets.group(2))
            result["packet_loss_percent"] = int(m_packets.group(3))
        else:
            # More tolerant alternative regex if the exact phrasing differs
            m_packets_alt = re.search(r"(\d+)\s+packets transmitted.*?(\d+)\s+received.*?(\d+)%", out)
            if m_packets_alt:
                result["packets_sent"] = int(m_packets_alt.group(1))
                result["packets_received"] = int(m_packets_alt.group(2))
                result["packet_loss_percent"] = int(m_packets_alt.group(3))

        # RTT line example:
        #   rtt min/avg/max/mdev = 0.026/0.026/0.026/0.000 ms
        m_rtt = re.search(r"rtt [a-z/]+ = ([0-9.]+)/([0-9.]+)/([0-9.]+)/", out)
        if m_rtt:
            result["rtt_min_ms"] = float(m_rtt.group(1))
            result["rtt_avg_ms"] = float(m_rtt.group(2))
            result["rtt_max_ms"] = float(m_rtt.group(3))

    # If ping is successful and DICOM parameters are provided, try DICOM echo
    if rc == 0 and ae_title and port:
        try:
            dicom_result = dicom_echo(target_host, int(port), ae_title)
            result["dicom_echo_status"] = dicom_result.get("status", "UNKNOWN")
            result["dicom_echo_message"] = dicom_result.get("message", "")
        except Exception as e:
            result["dicom_echo_status"] = "ERROR"
            result["dicom_echo_message"] = str(e)

    # Include the raw output in the result for reference 
    # (optional, can be large)
    return result

def append_result_to_csv(result, path=None):
    """
    Append a single result dict to a CSV file (ping_results.csv next to script by default).
    Writes a header row the first time the file is created.
    """
    if path is None:
        try:
            base = os.path.dirname(__file__)
        except NameError:
            base = os.getcwd()
        path = os.path.join(base, "ping_results.csv")

    # Columns we will write to the CSV file
    fieldnames = [
        "timestamp","host","packets_sent","packets_received","packet_loss_percent",
        "rtt_min_ms","rtt_avg_ms","rtt_max_ms","returncode","dicom_echo_status","dicom_echo_message","raw_output"
    ]

    write_header = not os.path.exists(path)
    # Ensure the target directory exists before opening the file
    os.makedirs(os.path.dirname(path), exist_ok=True)

    # Open the file in append mode and write the row (create header if needed)
    with open(path, "a", newline='', encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()
        # Build a row using only the expected columns (missing keys become empty strings)
        row = {k: result.get(k, "") for k in fieldnames}
        writer.writerow(row)


def dicom_echo(ip, port, ae_title):
    """
    Send a DICOM C-ECHO request to verify connectivity with a DICOM server.
    
    - ip: IP address of the DICOM server
    - port: Port number of the DICOM server
    - ae_title: AE Title of the DICOM server
    
    Returns a dict with status and message.
    """
    try:
        # Crear una entidad de aplicación (AE) para el cliente
        ae = AE()
        
        # Agregar el contexto soportado para verificación (C-ECHO)
        ae.add_requested_context("1.2.840.10008.1.1")
        
        # Intentar asociarse con el servidor DICOM
        assoc = ae.associate(ip, port, ae_title=ae_title)
        
        if assoc.is_established:
            # Enviar la solicitud C-ECHO
            status = assoc.send_c_echo()
            
            # Liberar la asociación
            assoc.release()
            
            # Retornar resultado exitoso
            echo_status = "OK" if status.Status == 0 else "FAILED"
            message = f"DICOM Echo - Status: {status.Status}"
            print(f"{ae_title}: {message}")
            return {"status": echo_status, "message": message}
        else:
            error_msg = f"DICOM connection failed for {ae_title}"
            print(error_msg)
            return {"status": "FAILED", "message": error_msg}
    except Exception as e:
        error_msg = f"DICOM echo error: {str(e)}"
        print(error_msg)
        return {"status": "ERROR", "message": error_msg}

# Llamar a la función con los parámetros especificados


#determina si se ejecuta como script principal y no como módulo importado, entonces ejecuta el bloque de código siguiente
if __name__ == "__main__":
    
    # Determine the hosts CSV next to this script and load hosts
    csv_path = os.path.join(os.path.dirname(__file__), "hosts.csv")
    # llama a la función de carga de hosts, que devuelve un dict de nombre amigable -> host/IP
    
    
    hosts = load_hosts_from_csv(csv_path)

    
    # Where results will be written
    results_file = os.path.join(os.path.dirname(__file__), "ping_results.csv")

    # Iterate over friendly name -> ip entries and run pings
    for name, host in hosts.items():
        print("\n==============================")
        print(f"Pinging {name} ({host})")
        # Run ping and parse results into a dict
        
        
        res = ping_host_capture(host, count=2)
        # Attach the friendly name (keeps it available in the result dict)
        res["host_name"] = name
        # Overwrite 'host' field with a combined string so CSV shows both name and IP
        res["host"] = f"{name} ({host})"
        # Append the parsed result to the CSV file
        
        
        append_result_to_csv(res, results_file)
        print(f"Result written to {results_file}")