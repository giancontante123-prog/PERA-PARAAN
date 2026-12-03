## Pera-Paraan

Pera-Paraan is a static website built with HTML, CSS, vanilla JavaScript, and the product catalog in `js.js`. It has no application server, database, customer accounts, admin dashboard, or build step.

### Deploy to Vercel

1. Import the repository into Vercel.
2. Set the project root directory to `PERA-PARAAN`.
3. Choose the **Other** framework preset. Leave the build command empty and set the output directory to `.`.
4. Deploy. The site entry point is `index.html`; the other pages are static HTML files in the same folder.

File names and asset paths are case-sensitive on Vercel. Keep the existing capitalization, spaces, and folder structure when changing files.

### Preview locally

Open the folder with a static file server such as the VS Code Live Server extension. No application server or package installation is required. Opening `ITEMS.HTML` directly as a `file://` URL may prevent browser storage from working consistently.

### Show the Wi-Fi LAN IP with Flask

The website remains static. To print this computer's current LAN IP using the optional Flask helper, install Flask if needed and run:

```powershell
python -m pip install Flask
python show_lan_ip.py
```

The helper prints the local and LAN URLs and exposes the detected address as JSON at `/`. It does not host the website; use Live Server to preview the site. Other devices can connect to the Flask helper only while they are on the same network and the computer's firewall allows port 5000.

### Cart and checkout

The cart is stored in the browser's LocalStorage on the current device and website origin. It is not synchronized or backed up, and can be edited or cleared by the user. Browser storage can be disabled or run out of space. Checkout displays a confirmation for the current visit only; the site does not save order history, reserve stock, process payment, or notify the seller. Customers must contact Pera-Paraan directly to place and confirm an order.