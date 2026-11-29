## Pera-Paraan local shop

The shop uses `products.json` as its initial product list, Flask for the local web server and JSON API, and SQLite for products, orders, and order items. Products are inserted from JSON only when their IDs are not already in SQLite, so initializing the database does not reset current stock or existing orders.

### Run in VS Code on Windows

Open a PowerShell terminal in this folder and run:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app init-db
.\.venv\Scripts\python.exe app.py
```

Open the shop on this computer at <http://127.0.0.1:5000/ITEMS.HTML>. On another device connected to the same Wi-Fi/LAN, use this computer's IPv4 address, for example `http://192.168.0.113:5000/ITEMS.HTML` (the address can change). Do not open the shop by double-clicking the HTML file; checkout needs the Flask API.

For local debugging only, stop the server, run `$env:FLASK_DEBUG = "1"` in PowerShell, then start `.\.venv\Scripts\python.exe app.py`. Debug mode binds only to `127.0.0.1`; LAN access is disabled until you remove it with `Remove-Item Env:FLASK_DEBUG` and restart the app.

### Orders dashboard

The unlinked dashboard is at <http://127.0.0.1:5000/dashboard>. It has no login, as requested, and is restricted to loopback requests, so it is only available from this computer. Do not port-forward the app or expose it to the public internet; the dashboard displays customer order details.

### Database and tests

SQLite is stored at `instance/pera_paraan.sqlite3` and is created automatically. The `init-db` command can be run again safely; it preserves existing stock and orders. To run the focused tests:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The checkout API is `POST /api/orders`; product data is available from `GET /api/products`. The server validates stock and prices and saves each order and its item snapshots in one SQLite transaction. Payment is not processed by this site.