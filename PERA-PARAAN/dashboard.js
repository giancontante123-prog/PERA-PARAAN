const productForm = document.querySelector('#product-form');
const productList = document.querySelector('#product-list');
const formNotice = document.querySelector('#form-notice');
const saveButton = document.querySelector('#save-product');
const cancelButton = document.querySelector('#cancel-edit');
const searchInput = document.querySelector('#product-search');
const inventorySearch = document.querySelector('#inventory-search');
const inventoryTableBody = document.querySelector('#inventory-table-body');
const ordersList = document.querySelector('#orders-list');
const ordersSearch = document.querySelector('#order-search');
const orderStatusFilter = document.querySelector('#order-status-filter');
const ordersResult = document.querySelector('#orders-result');
const ordersNotice = document.querySelector('#orders-notice');
const products = [];
const orders = [];
let editingProductId = null;
let productsRefreshPromise = null;
let stockFieldEdited = false;

const fields = {
	name: document.querySelector('#product-name'),
	collection: document.querySelector('#product-category'),
	price: document.querySelector('#product-price'),
	originalPrice: document.querySelector('#product-original-price'),
	discount: document.querySelector('#product-discount'),
	stock: document.querySelector('#product-stock'),
	label: document.querySelector('#product-label'),
	image: document.querySelector('#product-image'),
	alt: document.querySelector('#product-alt'),
	available: productForm.elements.available,
	bestseller: productForm.elements.bestseller,
	comingSoon: productForm.elements.comingSoon
};

function showNotice(message, isError = false) {
	formNotice.textContent = message;
	formNotice.classList.toggle('is-success', !isError);
	formNotice.hidden = false;
}

function showOrdersNotice(message, isError = false) {
	ordersNotice.textContent = message;
	ordersNotice.classList.toggle('is-success', !isError);
	ordersNotice.hidden = false;
}

async function requestJson(url, options = {}) {
	const response = await fetch(url, {
		...options,
		headers: {
			...(options.body ? { 'Content-Type': 'application/json' } : {}),
			...options.headers
		}
	});
	const responseBody = await response.text();
	let result;
	try {
		result = JSON.parse(responseBody);
	} catch (error) {
		if (!(error instanceof SyntaxError)) throw error;
		const endpoint = new URL(url, window.location.href).pathname;
		throw new Error(`The server returned an invalid response for ${endpoint} (HTTP ${response.status}).`);
	}
	if (!response.ok) throw new Error(result.error || 'The request could not be completed.');
	return result;
}

function refreshProducts() {
	if (!productsRefreshPromise) {
		productsRefreshPromise = requestJson('/api/admin/products')
			.then((items) => {
				products.splice(0, products.length, ...items);
				if (editingProductId !== null && !stockFieldEdited) {
					const editedProduct = items.find(
						(product) => product.id === editingProductId
					);
					if (editedProduct) fields.stock.value = String(editedProduct.stock);
				}
				renderProducts();
			})
			.finally(() => {
				productsRefreshPromise = null;
			});
	}
	return productsRefreshPromise;
}

function updateSummary() {
	document.querySelector('#total-count').textContent = String(products.length);
	document.querySelector('#available-count').textContent = String(
		products.filter((product) => product.available && product.stock > 0).length
	);
	document.querySelector('#unavailable-count').textContent = String(
		products.filter((product) => !product.available || product.stock === 0).length
	);
	document.querySelector('#pending-order-count').textContent = String(
		orders.filter((order) => order.status.toLowerCase() === 'pending').length
	);
	document.querySelector('#order-count-badge').textContent = String(orders.length);
}

function inventoryMessageRow(message) {
	const row = document.createElement('tr');
	const cell = document.createElement('td');
	cell.className = 'inventory-empty-state';
	cell.colSpan = 4;
	cell.textContent = message;
	row.append(cell);
	return row;
}

function renderInventory() {
	const query = inventorySearch.value.trim().toLocaleLowerCase();
	const matchingProducts = products.filter((product) =>
		product.name.toLocaleLowerCase().includes(query)
	);
	const availableProducts = products.filter(
		(product) => product.available && product.stock > 0
	).length;
	const unavailableProducts = products.length - availableProducts;
	const totalUnits = products.reduce((total, product) => total + product.stock, 0);

	document.querySelector('#inventory-unit-count').textContent = String(totalUnits);
	document.querySelector('#inventory-product-count').textContent = String(availableProducts);
	document.querySelector('#inventory-unavailable-count').textContent = String(unavailableProducts);
	document.querySelector('#inventory-result').textContent =
		`${matchingProducts.length} of ${products.length} products shown`;

	inventoryTableBody.replaceChildren();
	if (matchingProducts.length === 0) {
		inventoryTableBody.append(
			inventoryMessageRow(
				products.length === 0
					? 'No products are in your inventory yet.'
					: 'No products match your search.'
			)
		);
		return;
	}

	matchingProducts.forEach((product) => {
		const row = document.createElement('tr');
		const name = document.createElement('th');
		name.scope = 'row';
		name.textContent = product.name;
		const category = document.createElement('td');
		category.textContent = product.collection === 'special' ? 'Special products' : 'Stickers';
		const stock = document.createElement('td');
		stock.className = 'inventory-stock-count';
		stock.textContent = String(product.stock);
		const statusCell = document.createElement('td');
		const status = document.createElement('span');
		const isAvailable = product.available && product.stock > 0;
		status.className = `availability-badge ${isAvailable ? 'is-available' : 'is-unavailable'}`;
		status.textContent = isAvailable
			? 'Available'
			: product.available
				? 'Out of stock'
				: 'Not available';
		statusCell.append(status);
		row.append(name, category, stock, statusCell);
		inventoryTableBody.append(row);
	});
}

function formatCurrency(amount) {
	return new Intl.NumberFormat('en-PH', {
		style: 'currency',
		currency: 'PHP',
		maximumFractionDigits: 2
	}).format(amount);
}

function formatOrderDate(value) {
	const parsedDate = new Date(value);
	return Number.isNaN(parsedDate.getTime())
		? value
		: parsedDate.toLocaleString('en-PH', { dateStyle: 'medium', timeStyle: 'short' });
}

function createOrderCard(order) {
	const card = document.createElement('article');
	card.className = 'order-card';

	const header = document.createElement('div');
	header.className = 'order-card-header';
	const reference = document.createElement('div');
	const orderId = document.createElement('h3');
	orderId.textContent = order.id;
	const submittedAt = document.createElement('p');
	submittedAt.textContent = `Submitted ${formatOrderDate(order.createdAt)}`;
	reference.append(orderId, submittedAt);

	const status = document.createElement('span');
	const normalizedStatus = order.status.toLowerCase();
	status.className = `order-status status-${['pending', 'completed', 'cancelled'].includes(normalizedStatus) ? normalizedStatus : 'other'}`;
	status.textContent = order.status;
	header.append(reference, status);

	const customer = document.createElement('div');
	customer.className = 'order-customer';
	const customerName = document.createElement('strong');
	customerName.textContent = order.customer.name;
	const contact = document.createElement('span');
	contact.textContent = order.customer.contact;
	customer.append(customerName, contact);

	const fulfillment = document.createElement('p');
	fulfillment.className = 'order-fulfillment';
	const fulfillmentDetails = [order.fulfillment.method];
	if (order.fulfillment.method === 'pickup') {
		if (order.fulfillment.pickupCampus) fulfillmentDetails.push(order.fulfillment.pickupCampus);
		if (order.fulfillment.pickupDate) fulfillmentDetails.push(order.fulfillment.pickupDate);
		if (order.fulfillment.pickupTime) fulfillmentDetails.push(order.fulfillment.pickupTime);
	}
	fulfillment.textContent = `Fulfillment: ${fulfillmentDetails.join(' · ')}`;

	const itemList = document.createElement('ul');
	itemList.className = 'order-items';
	order.items.forEach((item) => {
		const itemRow = document.createElement('li');
		const itemDescription = document.createElement('span');
		itemDescription.textContent = `${item.quantity} × ${item.productName}`;
		const itemTotal = document.createElement('strong');
		itemTotal.textContent = formatCurrency(item.lineTotal);
		itemRow.append(itemDescription, itemTotal);
		itemList.append(itemRow);
	});

	const footer = document.createElement('div');
	footer.className = 'order-card-footer';
	const terms = document.createElement('span');
	terms.textContent = order.termsAccepted ? 'Terms accepted' : 'Terms not accepted';
	const total = document.createElement('strong');
	total.textContent = `Total ${formatCurrency(order.total)}`;
	footer.append(terms, total);

	const controls = document.createElement('div');
	controls.className = 'order-admin-controls';
	const statusSelect = document.createElement('select');
	statusSelect.className = 'order-status-select';
	statusSelect.setAttribute('aria-label', `Update status for ${order.id}`);
	[
		['Pending', 'Pending'],
		['Cancelled', 'Cancelled'],
		['Completed', 'Completed']
	].forEach(([value, label]) => {
		const option = document.createElement('option');
		option.value = value;
		option.textContent = label;
		statusSelect.append(option);
	});
	statusSelect.value = order.status;
	const updateButton = document.createElement('button');
	updateButton.className = 'order-control-button save-order-status';
	updateButton.type = 'button';
	updateButton.textContent = 'Save status';
	updateButton.disabled = true;
	statusSelect.addEventListener('change', () => {
		updateButton.disabled = statusSelect.value === order.status;
	});
	updateButton.addEventListener('click', () => {
		updateOrderStatus(order, statusSelect.value, updateButton);
	});
	controls.append(statusSelect, updateButton);

	card.append(header, customer, fulfillment, itemList);
	if (order.notes) {
		const notes = document.createElement('p');
		notes.className = 'order-notes';
		notes.textContent = `Customer note: ${order.notes}`;
		card.append(notes);
	}
	card.append(footer, controls);
	return card;
}

function renderOrders() {
	const query = ordersSearch.value.trim().toLocaleLowerCase();
	const status = orderStatusFilter.value;
	const matchingOrders = orders.filter((order) => {
		const matchesQuery = `${order.id} ${order.customer.name} ${order.customer.contact}`
			.toLocaleLowerCase()
			.includes(query);
		const matchesStatus = status === 'all' || order.status.toLowerCase() === status;
		return matchesQuery && matchesStatus;
	});

	ordersList.replaceChildren();
	if (matchingOrders.length === 0) {
		const emptyState = document.createElement('p');
		emptyState.className = 'empty-state';
		emptyState.textContent = orders.length === 0
			? 'No order requests have been submitted yet.'
			: 'No orders match these filters.';
		ordersList.append(emptyState);
	} else {
		matchingOrders.forEach((order) => ordersList.append(createOrderCard(order)));
	}
	ordersResult.textContent = `${matchingOrders.length} order${matchingOrders.length === 1 ? '' : 's'} shown`;
	updateSummary();
}

async function updateOrderStatus(order, status, button) {
	button.disabled = true;
	try {
		const result = await requestJson(`/api/admin/orders/${encodeURIComponent(order.id)}`, {
			method: 'PATCH',
			body: JSON.stringify({ status })
		});
		order.status = result.status;
		renderOrders();
		try {
			await refreshProducts();
		} catch (error) {
			showOrdersNotice(
				`Order status saved, but inventory could not be refreshed: ${error.message}`,
				true
			);
			return;
		}
		showOrdersNotice(`Order ${order.id} marked ${result.status.toLowerCase()}.`);
	} catch (error) {
		showOrdersNotice(error.message, true);
		button.disabled = false;
	}
}

function selectDashboardView(view) {
	document.querySelectorAll('[data-dashboard-view]').forEach((button) => {
		const isSelected = button.dataset.dashboardView === view;
		button.classList.toggle('is-active', isSelected);
		button.setAttribute('aria-pressed', String(isSelected));
	});
	document.querySelector('#products-view').hidden = view !== 'products';
	document.querySelector('#inventory-view').hidden = view !== 'inventory';
	document.querySelector('#orders-view').hidden = view !== 'orders';
}

function createProductCard(product) {
	const card = document.createElement('article');
	card.className = 'managed-product';

	const imageContainer = document.createElement('div');
	imageContainer.className = 'managed-product-image';
	if (product.image) {
		const image = document.createElement('img');
		image.src = product.image;
		image.alt = product.alt || product.name;
		image.loading = 'lazy';
		image.addEventListener('error', () => {
			image.remove();
			const placeholder = document.createElement('span');
			placeholder.className = 'image-placeholder';
			placeholder.textContent = 'Image unavailable';
			imageContainer.append(placeholder);
		}, { once: true });
		imageContainer.append(image);
	} else {
		const placeholder = document.createElement('span');
		placeholder.className = 'image-placeholder';
		placeholder.textContent = product.comingSoon ? 'Coming soon' : 'No image';
		imageContainer.append(placeholder);
	}
	card.append(imageContainer);

	const details = document.createElement('div');
	details.className = 'managed-product-info';
	const badges = document.createElement('div');
	badges.className = 'product-topline';
	const category = document.createElement('span');
	category.className = 'category-badge';
	category.textContent = product.collection === 'special' ? 'SPECIAL' : 'STICKER';
	const availability = document.createElement('span');
	const isAvailable = product.available && product.stock > 0;
	availability.className = `availability-badge ${isAvailable ? 'is-available' : 'is-unavailable'}`;
	availability.textContent = isAvailable ? 'AVAILABLE' : 'UNAVAILABLE';
	badges.append(category, availability);

	const name = document.createElement('h3');
	name.textContent = product.name;
	const meta = document.createElement('p');
	meta.className = 'managed-product-meta';
	const price = document.createElement('span');
	price.textContent = `Price ${new Intl.NumberFormat('en-PH', {
		style: 'currency',
		currency: 'PHP',
		maximumFractionDigits: 2
	}).format(product.price)}`;
	const stock = document.createElement('span');
	stock.textContent = `Available stock: ${product.stock}`;
	meta.append(price, stock);

	const actions = document.createElement('div');
	actions.className = 'product-actions';
	const editButton = document.createElement('button');
	editButton.className = 'product-action edit-product';
	editButton.type = 'button';
	editButton.textContent = 'Edit';
	editButton.addEventListener('click', () => beginEdit(product));
	const removeButton = document.createElement('button');
	removeButton.className = 'product-action remove-product';
	removeButton.type = 'button';
	removeButton.textContent = 'Remove';
	removeButton.addEventListener('click', () => removeProduct(product));
	actions.append(editButton, removeButton);

	details.append(badges, name, meta, actions);
	card.append(details);
	return card;
}

function renderProducts() {
	const query = searchInput.value.trim().toLocaleLowerCase();
	const shownProducts = products.filter((product) => product.name.toLocaleLowerCase().includes(query));
	productList.replaceChildren();
	if (shownProducts.length === 0) {
		const emptyState = document.createElement('p');
		emptyState.className = 'empty-state';
		emptyState.textContent = query ? 'No products match your search.' : 'No products yet. Add your first product using the form.';
		productList.append(emptyState);
	} else {
		shownProducts.forEach((product) => productList.append(createProductCard(product)));
	}
	updateSummary();
	renderInventory();
}

function beginEdit(product) {
	editingProductId = product.id;
	stockFieldEdited = false;
	fields.name.value = product.name;
	fields.collection.value = product.collection;
	fields.price.value = String(product.price);
	fields.originalPrice.value = product.originalPrice ?? '';
	fields.discount.value = String(product.discount ?? 0);
	fields.stock.value = String(product.stock);
	fields.label.value = product.label || '';
	fields.image.value = product.image || '';
	fields.alt.value = product.alt || '';
	fields.available.checked = product.available;
	fields.bestseller.checked = product.bestseller;
	fields.comingSoon.checked = product.comingSoon;
	document.querySelector('#form-mode').textContent = 'EDIT LISTING';
	document.querySelector('#editor-heading').textContent = 'Update product';
	saveButton.textContent = 'Save changes';
	cancelButton.hidden = false;
	formNotice.hidden = true;
	fields.name.focus();
}

function resetForm() {
	editingProductId = null;
	stockFieldEdited = false;
	productForm.reset();
	fields.available.checked = true;
	fields.discount.value = '0';
	fields.stock.value = '0';
	document.querySelector('#form-mode').textContent = 'NEW LISTING';
	document.querySelector('#editor-heading').textContent = 'Add a product';
	saveButton.textContent = 'Add product';
	cancelButton.hidden = true;
	formNotice.hidden = true;
}

function readForm() {
	return {
		name: fields.name.value.trim(),
		collection: fields.collection.value,
		price: Number(fields.price.value),
		originalPrice: fields.originalPrice.value === '' ? null : Number(fields.originalPrice.value),
		discount: Number(fields.discount.value || 0),
		stock: Number(fields.stock.value),
		label: fields.label.value.trim(),
		image: fields.image.value.trim(),
		alt: fields.alt.value.trim(),
		available: fields.available.checked,
		bestseller: fields.bestseller.checked,
		comingSoon: fields.comingSoon.checked
	};
}

productForm.addEventListener('submit', async (event) => {
	event.preventDefault();
	saveButton.disabled = true;
	formNotice.hidden = true;
	try {
		const productData = readForm();
		const isEditing = editingProductId !== null;
		if (isEditing && !stockFieldEdited) delete productData.stock;
		const result = await requestJson(
			isEditing ? `/api/admin/products/${encodeURIComponent(editingProductId)}` : '/api/admin/products',
			{
				method: isEditing ? 'PATCH' : 'POST',
				body: JSON.stringify(productData)
			}
		);
		const index = products.findIndex((product) => product.id === result.product.id);
		if (index === -1) products.push(result.product);
		else products[index] = result.product;
		renderProducts();
		resetForm();
		showNotice(isEditing ? 'Product changes saved.' : 'Product added to your shop.');
	} catch (error) {
		showNotice(error.message, true);
	} finally {
		saveButton.disabled = false;
	}
});

async function removeProduct(product) {
	if (!window.confirm(`Remove "${product.name}" from the catalog?`)) return;
	try {
		await requestJson(`/api/admin/products/${encodeURIComponent(product.id)}`, { method: 'DELETE' });
		const index = products.findIndex((item) => item.id === product.id);
		if (index !== -1) products.splice(index, 1);
		if (editingProductId === product.id) resetForm();
		renderProducts();
		showNotice(`${product.name} was removed.`);
	} catch (error) {
		showNotice(error.message, true);
	}
}

cancelButton.addEventListener('click', resetForm);
fields.stock.addEventListener('input', () => {
	stockFieldEdited = true;
});
searchInput.addEventListener('input', renderProducts);
inventorySearch.addEventListener('input', renderInventory);
ordersSearch.addEventListener('input', renderOrders);
orderStatusFilter.addEventListener('change', renderOrders);
window.addEventListener('focus', () => {
	refreshProducts().catch((error) => {
		showNotice(`Unable to refresh inventory: ${error.message}`, true);
	});
});
window.setInterval(() => {
	if (document.visibilityState !== 'visible') return;
	refreshProducts().catch((error) => {
		document.querySelector('#inventory-result').textContent =
			`Stock may be out of date: ${error.message}`;
	});
}, 5000);
document.querySelectorAll('[data-dashboard-view]').forEach((button) => {
	button.addEventListener('click', () => selectDashboardView(button.dataset.dashboardView));
});

refreshProducts()
	.catch((error) => {
		productList.replaceChildren();
		const emptyState = document.createElement('p');
		emptyState.className = 'empty-state';
		emptyState.textContent = `Unable to load products: ${error.message}`;
		productList.append(emptyState);
		inventoryTableBody.replaceChildren(
			inventoryMessageRow(`Unable to load inventory: ${error.message}`)
		);
		document.querySelector('#inventory-result').textContent = '';
	});

requestJson('/api/admin/orders')
	.then((items) => {
		orders.push(...items);
		renderOrders();
	})
	.catch((error) => {
		ordersList.replaceChildren();
		const emptyState = document.createElement('p');
		emptyState.className = 'empty-state';
		emptyState.textContent = `Unable to load orders: ${error.message}`;
		ordersList.append(emptyState);
		ordersResult.textContent = '';
	});
