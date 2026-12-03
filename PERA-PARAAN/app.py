import socket

from flask import Flask, jsonify


app = Flask(__name__)


def get_lan_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
        connection.connect(("192.0.2.1", 80))
        return connection.getsockname()[0]


@app.route("/")
def show_ip():
    lan_ip = get_lan_ip()
    return jsonify(ip=lan_ip, url=f"http://{lan_ip}:5000")


if __name__ == "__main__":
    lan_ip = get_lan_ip()
    print(f"Wireless LAN IP: {lan_ip}")
    print(f"Open on this computer: http://127.0.0.1:5000")
    print(f"Open on devices on the same network: http://{lan_ip}:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)
