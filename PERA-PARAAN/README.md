## Pera-Paraan

Pera-Paraan is a Flask application for serving the shop and saving checkout requests. The product catalog is in `products.json`, SQLite stores products and orders in `instance/peraparaan.sqlite3`, and each successful checkout is also written to `instance/orders.json`.

### Deploy to Vercel

1. Import the repository into Vercel.
2. Set the project root directory to `PERA-PARAAN`.
3. Choose the **Other** framework preset. Leave the build command empty and set the output directory to `.`.
4. Deploy. This serves the static site only; checkout persistence requires running the Flask app on a server with a persistent filesystem.

File names and asset paths are case-sensitive on Vercel. Keep the existing capitalization, spaces, and folder structure when changing files.

### Run Flask locally

```powershell
py -m pip install -r requirements.txt
py app.py
```

Open `http://127.0.0.1:5000` in a browser. The app also prints the LAN address for access from devices on the same network. Flask creates the SQLite database and imports any existing `instance/orders.json` orders on first run. Products in `products.json` are synchronized into SQLite when the app starts.

### Manage products

With Flask running, open `http://127.0.0.1:5000/dashboard`. The dashboard lets you add products, edit their prices, stock, categories, images, labels, and availability, or remove products. Its **Orders** view lists saved checkout requests with customer, fulfillment, item, total, and status details, with search and status filters. You can mark an order Pending, Cancelled, or Completed, or permanently remove it. Product changes are saved to SQLite and `products.json`; order status changes and removals are saved to SQLite and `instance/orders.json`. Use an image path inside the project (such as `images/item2.jpg`) or an HTTP(S) image URL. The dashboard and its management API are restricted to this computer and are not available to other devices on the LAN.

### Cart and checkout

The cart remains in browser LocalStorage. Checkout is pickup-only at PUP Main or PUP Sto. Tomas. Flask verifies product prices and availability, saves each order and its line items to SQLite, and updates `instance/orders.json`. Orders are order requests only: checkout does not process payment, reserve stock, or notify the seller. Customers must contact Pera-Paraan directly to confirm availability and arrange payment and pickup.