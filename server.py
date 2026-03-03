import socket
import threading
import datetime
import sys

# Command codes
AUTH, HBT, LAP, LPF, PUB, SCH, GET, UNP = range(8)

class Server:
    def __init__(self, host='127.0.0.1', port=50000, credentials_file="credentials.txt"):
        self.host = host
        self.port = port
        self.client_sockets = {}
        self.active_users = {} 
        self.file_registry = {} 
        self.credentials = self.load_credentials(credentials_file)
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind((self.host, self.port))
        self.exit_event = threading.Event()

    def load_credentials(self, credentials_file):
        credentials = {}
        with open('server\\credentials.txt', 'r') as f:
            for line in f:
                username, password = line.strip().split(" ", 1)
                credentials[username] = password
        return credentials

    def log_message(self, client_port, message):
        time_stamp = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
        print(f"{time_stamp}: {client_port}: {message}")

    def send_response(self, addr, command, message):
        self.socket.sendto(bytes([command]) + message.encode(), addr)

    def start(self):
        print(f"Server listening on {self.host}:{self.port}")
        threading.Thread(target=self.listen_for_messages).start()

    def listen_for_messages(self):
        while not self.exit_event.is_set():
            message, addr = self.socket.recvfrom(1024)
            command = int(message[0])
            data = message[1:].decode()
            if command == AUTH:
                self.authenticate(data, addr)
            elif command == HBT:
                self.handle_heartbeat(data, addr)
            elif command == LAP:
                self.list_active_peers(data, addr)
            elif command == LPF:
                self.list_published_files(data, addr)
            elif command == PUB:
                self.publish_file(data, addr)
            elif command == SCH:
                self.search_file(data, addr)
            elif command == GET:
                self.send_peer_info_for_get(data, addr)
            elif command == UNP:
                self.unpublish_file(data, addr)

    def authenticate(self, data, addr):
        username, password, client_tcp_port = data.split(" ")
        if self.credentials.get(username) == password and username not in self.active_users:
            self.active_users[username] = (addr[0], client_tcp_port)
            self.send_response(addr, AUTH, "OK")
            self.log_message(addr[1], f"Sent OK to {username} for AUTH")
        else:
            self.send_response(addr, AUTH, "FAIL")
            self.log_message(addr[1], f"Sent FAIL to {username} for AUTH")

    def handle_heartbeat(self, username, addr):
        if username in self.active_users:
            self.log_message(addr[1], f"Heartbeat received from {username}")

    def list_active_peers(self, username, addr):
        # Exclude the requesting user from the active peers list
        other_users = [user for user in self.active_users if user != username]
        if not other_users:
          self.send_response(addr, LAP, "No active peers")
          self.log_message(addr[1], f"Sent 'No active peers' to {username}")
        else:
          active_peers = ",".join(other_users)
          self.send_response(addr, LAP, f"{len(other_users)} {active_peers}")
          self.log_message(addr[1], f"Sent active peers list excluding {username}")

    def list_published_files(self, username, addr):
        files = self.file_registry.get(username, [])
        files_list = ",".join(files)
        self.send_response(addr, LPF, files_list)
        self.log_message(addr[1], f"Sent published files list for {username}")

    def publish_file(self, data, addr):
        username, filename = data.split(" ")
        if filename in self.file_registry.get(username, []):
          self.send_response(addr, PUB, "File already published.")
          self.log_message(addr[1], f"File '{filename}' already published by {username}")
        else:
          self.file_registry.setdefault(username, []).append(filename)
          self.send_response(addr, PUB, "OK")
          self.log_message(addr[1], f"Sent OK to {username} for PUB")

    def unpublish_file(self, data, addr):
        username, filename = data.split(" ")
        if filename in self.file_registry.get(username, []):
            self.file_registry[username].remove(filename)
            self.send_response(addr, UNP, "OK")
            self.log_message(addr[1], f"Sent OK to {username} for UNP")
        else:
            self.send_response(addr, UNP, "FAIL")
            self.log_message(addr[1], f"Sent FAIL to {username} for UNP")

    def search_file(self, data, addr):
        requester_username, substring = data.split(" ")
        matching_files = set()

        for fname, info in self.file_registry.items():
            if requester_username == fname or fname not in self.active_users:
                continue
            for file_info in info:
                if substring in file_info:
                    matching_files.add(file_info)
        response = ",".join(matching_files)
        self.send_response(addr, SCH, response)
        self.log_message(addr[1], f"Sent OK to {requester_username} for SCH")

    def send_peer_info_for_get(self, data, addr):
        username, filename = data.split(" ")
        for user, (user_ip, user_port) in self.active_users.items():
            if user == username:
                continue
            if filename in self.file_registry.get(user, []):
                self.send_response(addr, GET, f"OK {user_ip} {user_port} {filename}")
                self.log_message(addr[1], f"Sent IP and port for file {filename} from {user}")
                return
        self.send_response(addr, GET, "FAIL File not found")
        self.log_message(addr[1], f"Sent FAIL for file {filename}")

    def stop(self):
        self.exit_event.set()
        self.socket.close()
        print("Server stopped.")

if __name__ == "__main__":
    if len(sys.argv) == 2:
        SERVER_PORT = int(sys.argv[1])
        server = Server(port=SERVER_PORT)
    else:
        server = Server()
    server.start()
    try:
        server.listen_for_messages()
    except KeyboardInterrupt:
        server.stop()