import socket
import threading
import os
import time
import sys
# Command codes
AUTH, HBT, LAP, LPF, PUB, SCH, GET, UNP = range(8)

class Client:
    def __init__(self, server_host='127.0.0.1', server_port=50000):
        self.server_host = server_host
        self.server_port = server_port
        self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.client_socket.settimeout(2)
        self.username = None
        self.authenticated = False
        self.exit_event = threading.Event()
        self.tcp_server = None

    def start_tcp_server(self):
        """Start a TCP server to allow P2P file downloads."""
        self.tcp_server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.tcp_server.bind(('0.0.0.0', 0))
        self.tcp_server.listen(1)
        self.tcp_port = self.tcp_server.getsockname()[1]
        print(f"init tcp server {self.tcp_port}")

    def on_tcp_server(self):
        while not self.exit_event.is_set():
            conn, addr = self.tcp_server.accept()  # Accept a new connection
            threading.Thread(target=self.handle_tcp_connection, args=(conn, addr)).start()

    def handle_tcp_connection(self, conn, addr):
        filename = conn.recv(1024).decode()
        file_path = os.path.join(self.username, filename)

        if os.path.isfile(file_path):
            file_size = os.path.getsize(file_path)
            with open(file_path, 'rb') as file:
                chunk = file.read(1024)
                while chunk:
                    conn.sendall(chunk)
                    chunk = file.read(1024)  
            print(f"documents {filename} transmission completed")
        else:
            conn.sendall(b"ERR: File not found")
            print(f"documents {filename} not found")

        conn.close()
        
    def authenticate(self):
        """Authenticate with the server using credentials from user input and send client TCP port."""
        self.start_tcp_server()  # Start TCP server before authentication
        threading.Thread(target=self.on_tcp_server).start()
        while not self.authenticated:
            username = input("Username: ")
            password = input("Password: ")
            self.send_command(AUTH, f"{username} {password} {self.tcp_port}")
            try:
                response, _ = self.client_socket.recvfrom(1024)
                command = int(response[0])
                data = response[1:].decode()
                if data == "OK":
                    self.authenticated = True
                    self.username = username
                    print("Authentication successful!")
                    if not os.path.exists(self.username):
                      os.makedirs(self.username)
                      print(f"Created folder for user: {self.username}")
                else:
                    print("Authentication failed. Try again.")
            except socket.timeout:
                print("No response from server. Retrying...")

    def send_heartbeat(self):
        """Send periodic heartbeat messages to the server to keep the session active."""
        while not self.exit_event.is_set():
            if self.authenticated:
                self.send_command(HBT, self.username)
            time.sleep(2)

    def send_command(self, command, data):
        """Send a command to the server with a specific command code and associated data."""
        self.client_socket.sendto(bytes([command]) + data.encode(), (self.server_host, self.server_port))

    def handle_server_response(self):
        """Handle responses from the server asynchronously."""
        while not self.exit_event.is_set():
            try:
                response, _ = self.client_socket.recvfrom(1024)
                command = int(response[0])
                data = response[1:]
                if command == LAP:
                    self.display_active_peers(data.decode())
                elif command == LPF:
                    self.display_published_files(data.decode())
                elif command == PUB:
                    if data.decode() == "OK":
                      print("File published successfully.")
                    else:
                      print(data.decode())
                elif command == UNP:
                    print("File unpublished successfully.")
                elif command == SCH:
                    self.display_search_results(data.decode())
                elif command == GET:
                    self.connect_and_download_file(data.decode())
            except socket.timeout:
                continue

    def display_active_peers(self, data):
        """Display a list of active peers based on server response."""
        if data == "No active peers":
          print(data)  
          return

        active_peers = data.split(",")
        if len(active_peers) == 0 or active_peers[0] == '':
          print("No active peers")
          return
    
        print(f"{len(active_peers)} active peer(s):")
        for peer in active_peers:
          print(peer)

    def display_published_files(self, data):
        """Display a list of files published by the user."""
        files = data.split(",")
        if len(files) == 0 or files[0] == '':
            print("No files published")
            return
        print(f"{len(files)} file(s) published:")
        for file in files:
            print(file)

    def display_search_results(self, data):
        """Display search results for files requested from the server."""
        results = data.split(",")
        if len(results) == 0 or results[0] == '':
            print("No files found")
            return
        print(f"{len(results)} result(s) found:")
        for result in results:
            print(result)

    def connect_and_download_file(self, data):
      """Connect to a peer via TCP and download the file."""
      message = data.split(" ")
      if message and message[0] != "OK":
          print(f"Failed to download file")
          return

      peer_ip, peer_port, filename = message[1:]
      peer_port = int(peer_port)
      print(f"Trying to connect to {peer_ip} on port {peer_port}")

      try:
          user_folder = os.path.join(os.getcwd(), self.username)
          if not os.path.exists(user_folder):
              os.makedirs(user_folder)
          file_path = os.path.join(user_folder, filename)
          
          with socket.create_connection((peer_ip, peer_port)) as s:
              s.sendall(filename.encode())  
              with open(file_path, 'wb') as f:
                  while True:
                      file_data = s.recv(1024)
                      if not file_data:
                          break
                      f.write(file_data)  
              print(f"File {filename} downloaded successfully and saved to {file_path}.")
      except Exception as e:
          print(f"Failed to download file: {e}")


    def execute_client_command(self):
        """Handle client commands from user input, sending them to the server as necessary."""
        while not self.exit_event.is_set():
            command = input("> ").strip()
            if command == "lap":
                self.send_command(LAP, f"{self.username}")
            elif command == "lpf":
                self.send_command(LPF, self.username)
            elif command.startswith("pub "):
              filename = command.split(" ")[1]
              file_full_path = os.path.join(self.username, filename)
              if not os.path.isfile(file_full_path):
                file_full_path = filename 
              if os.path.isfile(file_full_path):
                self.send_command(PUB, f"{self.username} {filename}")
                print(f"Publishing file: {file_full_path}")
              else:
                print("File not found.")
            elif command.startswith("sch "):
                filename = command.split(" ")[1]
                self.send_command(SCH, f"{self.username} {filename}")
            elif command.startswith("get "):
                filename = command.split(" ")[1]
                self.send_command(GET, f"{self.username} {filename}")
            elif command.startswith("unp "):
                filename = command.split(" ")[1]
                self.send_command(UNP, f"{self.username} {filename}")
            elif command == "xit":
                self.exit_event.set()
                print("Exiting client.")
                break
            else:
                print("Invalid command.")

    def start(self):
        """Initialize and start the client processes."""
        self.authenticate()
        threading.Thread(target=self.send_heartbeat).start()
        threading.Thread(target=self.handle_server_response).start()
        self.execute_client_command()


if __name__ == "__main__":
    if len(sys.argv) == 2:
        SERVER_PORT = int(sys.argv[1])
        client = Client(server_port=SERVER_PORT)
    else:
        client = Client()
    client.start()
