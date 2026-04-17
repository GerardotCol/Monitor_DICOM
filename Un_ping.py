import os                       # filesystem utilities
import platform                 # detect OS (Windows vs Unix)
import csv                      # read/write CSV files
import subprocess               # run external 'ping' command and capture output
import datetime                 # timestamps for results
import re                       # regular expressions to parse ping output

def load_hosts_from_csv(path=None):
    """
    Load a mapping of friendly name -> IP/host from a CSV file.
    If path is None it looks for 'hosts.csv' next to this script.
    Supports either a CSV with headers (name,ip) or a simple two-column CSV.
    Returns a dict: { "friendly-name": "ip_or_host", ... }
    """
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
            "local-server": "10.2.10.35",
            "router": "192.168.1.1",
            "google-dns": "8.8.8.8"
        }

    hosts = {}
    # Open the CSV and try using csv.DictReader (handles header rows)
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        # If headers include 'name' and ('ip' or 'host'), use those fields
        if reader.fieldnames and ('name' in reader.fieldnames and ('ip' in reader.fieldnames or 'host' in reader.fieldnames)):
            for row in reader:
                ip = row.get('ip') or row.get('host')  # accept either 'ip' or 'host' header
                name = row.get('name') or ip
                if ip:
                    hosts[name.strip()] = ip.strip()
        else:
            # Fallback: treat file as plain two-column CSV (name, ip)
            f.seek(0)
            simple = csv.reader(f)
            for row in simple:
                if len(row) >= 2:
                    hosts[row[0].strip()] = row[1].strip()
    return hosts

def ping_host_capture(target_host, count=4, timeout=None):
    """
    Run the system 'ping' command and parse its output.
    Returns a dict with timestamp, host, returncode and (when available)
    parsed packet and rtt statistics.

    - target_host: IP or hostname to ping
    - count: number of echo requests to send (mapped to -n on Windows, -c on Unix)
    - timeout: subprocess timeout in seconds (optional)
    """
    sysname = platform.system().lower()
    param = '-n' if sysname == 'windows' else '-c'     # correct ping flag per OS
    args = ["ping", param, str(count), target_host]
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
        "rtt_min_ms","rtt_avg_ms","rtt_max_ms","returncode","raw_output"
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