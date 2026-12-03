const shopDropdown = document.querySelector('.nav-dropdown');
const shopDropdownButton = document.querySelector('.nav-dropbtn');

if (shopDropdown && shopDropdownButton) {
	shopDropdownButton.addEventListener('click', (event) => {
		event.stopPropagation();
		shopDropdown.classList.toggle('is-open');
		const isOpen = shopDropdown.classList.contains('is-open');
		shopDropdownButton.setAttribute('aria-expanded', String(isOpen));
	});

	document.addEventListener('click', (event) => {
		if (!shopDropdown.contains(event.target)) {
			shopDropdown.classList.remove('is-open');
			shopDropdownButton.setAttribute('aria-expanded', 'false');
		}
	});
}

const productCatalog = [
	{ name: 'College Of Science', image: 'images/1.jpg', alt: 'College of Science sticker design', collection: 'stickers', price: 50, stock: 20, available: true },
	{ name: 'College Of Arts', image: 'images/arts 5.jpg', alt: 'College of Arts sticker design', collection: 'stickers', price: 37.5, originalPrice: 50, discount: 25, stock: 20, available: true },
	{ name: 'College Of Business Administration', image: 'images/BA 3.jpg', alt: 'College of Business Administration sticker design', collection: 'stickers', price: 50, stock: 20, available: true },
	{ name: 'College Of Education', image: 'images/educ 9.jpg', alt: 'College of Education sticker design', collection: 'stickers', price: 50, stock: 20, available: true },
	{ name: 'College Of Engineering', image: 'images/engr 10.jpg', alt: 'College of Engineering sticker design', collection: 'stickers', price: 37.5, originalPrice: 50, discount: 25, stock: 20, available: true },
	{ name: 'College Of Information Technology', image: 'images/IT 4.jpg', alt: 'College of Information Technology sticker design', collection: 'stickers', price: 50, stock: 20, available: true, bestseller: true },
	{ name: 'College Of Communication', image: 'images/item2.jpg', alt: 'College of Communication sticker design', collection: 'stickers', price: 37.5, originalPrice: 50, discount: 25, stock: 20, available: true },
	{ name: 'College Of Public Administration', image: 'images/pubad 11.jpg', alt: 'College of Public Administration sticker design', collection: 'stickers', price: 50, stock: 20, available: true, bestseller: true },
	{ name: 'College Of Social Science', image: 'images/social science 7.jpg', alt: 'College of Social Science sticker design', collection: 'stickers', price: 50, stock: 20, available: true },
	{ name: 'College Of Tourism', image: 'tourism 8.jpg', alt: 'College of Tourism sticker design', collection: 'stickers', price: 50, stock: 20, available: true },
	{ name: 'More Program', collection: 'stickers', comingSoon: true, available: false, stock: 0 },
	{ name: 'Birthday Items', image: 'images/birthday.jpg', alt: 'Birthday items', collection: 'special', label: 'SPECIAL PRODUCT', price: 150, available: false, stock: 0 },
	{ name: 'Invitation Cards', image: 'images/INVITAtion.jpg', alt: 'Invitation cards', collection: 'special', label: 'SPECIAL PRODUCT', price: 100, available: false, stock: 0 }
];

const productContainer = document.querySelector('.product-container');

function createProductCard(product) {
	const card = document.createElement('article');
	card.className = product.comingSoon ? 'product-card coming-soon-card' : 'product-card';
	card.dataset.collection = product.collection;
	card.dataset.available = String(product.available);
	card.dataset.stock = String(product.stock);
	if (product.price !== undefined) card.dataset.price = String(product.price);
	if (product.originalPrice !== undefined) card.dataset.originalPrice = String(product.originalPrice);
	if (product.discount !== undefined) card.dataset.discount = String(product.discount);
	if (product.bestseller) card.dataset.bestseller = 'true';
	if (product.comingSoon) card.dataset.comingSoon = 'true';

	const imageContainer = document.createElement('div');
	imageContainer.className = 'product-image';
	if (product.image) {
		const image = document.createElement('img');
		image.src = product.image;
		image.alt = product.alt;
		image.loading = 'lazy';
		imageContainer.append(image);
	}
	if (product.bestseller) {
		const ribbon = document.createElement('span');
		ribbon.className = 'bestseller-ribbon';
		ribbon.textContent = 'BEST SELLER';
		imageContainer.append(ribbon);
	}
	if (product.comingSoon) {
		const sticker = document.createElement('div');
		sticker.className = 'coming-soon-sticker';
		sticker.setAttribute('aria-label', 'More courses coming soon');
		const label = document.createElement('span');
		label.textContent = 'MORE PROGRAM';
		const status = document.createElement('strong');
		status.textContent = 'COMING SOON';
		sticker.append(label, status);
		imageContainer.append(sticker);
	}
	card.append(imageContainer);

	const info = document.createElement('div');
	info.className = 'product-info';
	if (product.label) {
		const label = document.createElement('p');
		label.className = 'product-label';
		label.textContent = product.label;
		info.append(label);
	}
	const title = document.createElement('h2');
	title.textContent = product.name;
	info.append(title);
	if (!product.comingSoon) {
		const button = document.createElement('button');
		button.className = 'product-button';
		button.type = 'button';
		button.textContent = 'VIEW ITEM';
		info.append(button);
	}
	card.append(info);
	return card;
}

if (productContainer) {
	productCatalog.forEach((product) => productContainer.append(createProductCard(product)));
}

	const collectionButtons = document.querySelectorAll('.shop-subnav-button');
	const productCards = document.querySelectorAll('.product-card');
	const productSearch = document.querySelector('#product-search');
	const searchEmpty = document.querySelector('.search-empty');
	const searchResults = document.querySelector('#shop-results');
	let activeCollection = 'stickers';

	function renderProducts() {
		const query = productSearch?.value.trim().toLocaleLowerCase() || '';
		let visibleCount = 0;

		productCards.forEach((card) => {
			const name = card.querySelector('h2').textContent.trim().toLocaleLowerCase();
			const matches = card.dataset.collection === activeCollection && name.includes(query);
			card.hidden = !matches;
			if (matches) visibleCount += 1;
		});

		if (searchEmpty) searchEmpty.hidden = visibleCount > 0;
		if (searchResults) {
			searchResults.textContent = visibleCount === 0 ? 'No matching products.' : `${visibleCount} product${visibleCount === 1 ? '' : 's'} found.`;
		}
	}

	function setCollection(selectedCollection) {
		activeCollection = selectedCollection;
		collectionButtons.forEach((button) => {
			const isActive = button.dataset.collection === selectedCollection;
			button.classList.toggle('is-active', isActive);
			button.setAttribute('aria-pressed', String(isActive));
		});
		renderProducts();

		const params = new URLSearchParams(window.location.search);
		params.set('category', selectedCollection);
		const newUrl = `${window.location.pathname}?${params.toString()}`;
		window.history.replaceState({}, '', newUrl);
	}

	collectionButtons.forEach((button) => {
		button.addEventListener('click', () => {
			setCollection(button.dataset.collection);
		});
	});
	productSearch?.addEventListener('input', renderProducts);

	const queryCategory = new URLSearchParams(window.location.search).get('category');
	const hashCategory = window.location.hash.replace('#', '');
	const requestedCollection = queryCategory || hashCategory;
	const initialCollection = [...collectionButtons].some((button) => button.dataset.collection === requestedCollection)
		? requestedCollection
		: 'stickers';

	if (collectionButtons.length && productCards.length) {
		setCollection(initialCollection);
	}

	const sliderSlides = document.querySelectorAll('.about-slide');
	if (sliderSlides.length) {
		let sliderIndex = 0;
		setInterval(() => {
			sliderSlides.forEach((slide, index) => {
				slide.classList.toggle('is-active', index === sliderIndex);
			});
			sliderIndex = (sliderIndex + 1) % sliderSlides.length;
		}, 2600);
	}

	const itemDialog = document.querySelector('.item-dialog');
	const dialogImage = document.querySelector('.dialog-image');
	const dialogTitle = document.querySelector('#dialog-title');
	const dialogCollection = document.querySelector('.dialog-collection');
	const dialogDiscount = document.querySelector('.dialog-discount');
	const dialogPrice = document.querySelector('.dialog-price');
	const dialogAvailability = document.querySelector('.dialog-availability');
	const dialogSubtotal = document.querySelector('.dialog-subtotal');
	const addToCartButton = document.querySelector('.add-to-cart');
	const itemQuantity = document.querySelector('.item-quantity');
	const closeDialogButton = document.querySelector('.dialog-close');
	const cartDialog = document.querySelector('.cart-dialog');
	const cartToggle = document.querySelector('.cart-toggle');
	const cartCloseButton = document.querySelector('.cart-close');
	const cartCount = document.querySelector('.cart-count');
	const cartItemsList = document.querySelector('.cart-items');
	const cartEmpty = document.querySelector('.cart-empty');
	const cartTotal = document.querySelector('.cart-total');
	const checkoutButton = document.querySelector('.checkout-open');
	const checkoutDialog = document.querySelector('.checkout-dialog');
	const checkoutCloseButton = document.querySelector('.checkout-close');
	const checkoutForm = document.querySelector('.checkout-form');
	const checkoutTotal = document.querySelector('.checkout-total-value');
	const confirmationDialog = document.querySelector('.order-confirmation-dialog');
	const confirmationCloseButton = document.querySelector('.confirmation-close');
	const confirmationDoneButton = document.querySelector('.confirmation-done');
	const confirmationCustomer = document.querySelector('.confirmation-customer');
	const confirmationOrderId = document.querySelector('.confirmation-order-id');
	const confirmationItems = document.querySelector('.confirmation-items');
	const confirmationTotal = document.querySelector('.confirmation-total strong');
	const fulfillmentSelect = document.querySelector('#fulfillment');
	const pickupDetails = document.querySelector('.pickup-details');
	const pickupDate = document.querySelector('#pickup-date');
	const pickupTime = document.querySelector('#pickup-time');
	const pickupCampus = document.querySelector('#pickup-campus');
	const cartNotice = document.querySelector('.cart-notice');
	const currency = new Intl.NumberFormat('en-PH', {
		style: 'currency',
		currency: 'PHP',
		maximumFractionDigits: 2
	});
	let selectedProduct = null;
	let cart = [];
	const products = new Map();
	let noticeTimeout;
	let storageReadFailed = false;
	let orderHistoryRemovalFailed = false;

	function readStoredCart() {
		try {
			const storedValue = localStorage.getItem('pera-paraan-cart');
			if (storedValue === null) return [];
			const parsedValue = JSON.parse(storedValue);
			if (Array.isArray(parsedValue)) return parsedValue;
			throw new TypeError('The saved cart is not an array.');
		} catch (error) {
			storageReadFailed = true;
			console.error('Unable to read the cart from browser storage.', error);
			return [];
		}
	}
	cart = readStoredCart();
	try {
		localStorage.removeItem('pera-paraan-orders');
	} catch (error) {
		orderHistoryRemovalFailed = true;
		console.error('Unable to remove old order history from browser storage.', error);
	}

	document.querySelectorAll('.product-card').forEach((card) => {
		const name = card.querySelector('h2').textContent.trim();
		products.set(name, {
			name,
			price: Number(card.dataset.price || 0),
			originalPrice: Number(card.dataset.originalPrice || card.dataset.price),
			discount: Number(card.dataset.discount || 0),
			available: card.dataset.available === 'true',
			stock: Number(card.dataset.stock || 0),
			collection: card.dataset.collection,
			card
		});
	});

	if (productContainer) {
		[...productCards]
			.sort((first, second) => Number(second.dataset.bestseller === 'true') - Number(first.dataset.bestseller === 'true'))
			.forEach((card) => productContainer.append(card));
	}

	const storedCart = cart;
	cart = storedCart.filter((item) => {
		if (!item || typeof item.name !== 'string') return false;
		const product = products.get(item.name);
		return product && product.available && Number.isFinite(item.quantity) && item.quantity > 0;
	}).map((item) => {
		const product = products.get(item.name);
		return { name: product.name, price: product.price, quantity: Math.min(Math.floor(item.quantity), product.stock) };
	}).filter((item) => item.quantity > 0);
	if (cart.length !== storedCart.length) {
		storageReadFailed = true;
		console.warn('Some invalid or unavailable saved cart items were ignored.');
	}

	function quantityInCart(productName) {
		return cart.find((item) => item.name === productName)?.quantity || 0;
	}

	function remainingStock(product) {
		return Math.max(0, product.stock - quantityInCart(product.name));
	}

	function showCartNotice(message, isWarning = false) {
		if (!cartNotice) return;
		cartNotice.textContent = message;
		cartNotice.setAttribute('role', isWarning ? 'alert' : 'status');
		cartNotice.classList.toggle('cart-notice-warning', isWarning);
		cartNotice.hidden = false;
		clearTimeout(noticeTimeout);
		noticeTimeout = setTimeout(() => {
			cartNotice.hidden = true;
		}, 2800);
	}

	function showOrderConfirmation(order) {
		if (!confirmationDialog || !confirmationCustomer || !confirmationOrderId || !confirmationItems || !confirmationTotal) return;
		if (cartNotice) cartNotice.hidden = true;
		clearTimeout(noticeTimeout);
		confirmationCustomer.textContent = order.customerName;
		confirmationOrderId.textContent = order.id;
		confirmationItems.replaceChildren();
		order.items.forEach((item) => {
			const entry = document.createElement('li');
			entry.textContent = `${item.quantity} × ${item.name} — ${currency.format(item.price * item.quantity)}`;
			confirmationItems.append(entry);
		});
		confirmationTotal.textContent = currency.format(order.total);
		confirmationDialog.showModal();
	}

	function updatePickupFields() {
		if (!fulfillmentSelect || !pickupDetails || !pickupDate || !pickupTime || !pickupCampus) return;
		const pickupSelected = fulfillmentSelect.value === 'pickup';
		pickupDetails.hidden = !pickupSelected;
		[pickupDate, pickupTime, pickupCampus].forEach((field) => {
			field.required = pickupSelected;
				field.disabled = !pickupSelected;
		});
		if (pickupTime) {
			pickupTime.min = '12:00';
			pickupTime.max = '18:00';
		}
		if (pickupSelected) {
			const today = new Date();
			const lastPickupDay = new Date(today);
			lastPickupDay.setDate(today.getDate() + 15);
			const toDateValue = (date) => {
				const localDate = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
				return localDate.toISOString().slice(0, 10);
			};
			pickupDate.min = toDateValue(today);
			pickupDate.max = toDateValue(lastPickupDay);
		}
	}

	fulfillmentSelect?.addEventListener('change', updatePickupFields);
	updatePickupFields();

	function renderCart() {
		if (!cartCount || !cartItemsList || !cartEmpty || !cartTotal) return;

		cartItemsList.replaceChildren();
		let itemCount = 0;
		let total = 0;

		cart.forEach((item, index) => {
			const product = products.get(item.name);
			itemCount += item.quantity;
			total += item.price * item.quantity;

			const row = document.createElement('li');
			row.className = 'cart-item';
			const details = document.createElement('div');
			const name = document.createElement('strong');
			name.textContent = item.name;
			const price = document.createElement('span');
			price.textContent = `${currency.format(item.price)} each`;
			const subtotal = document.createElement('strong');
			subtotal.className = 'cart-item-subtotal';
			subtotal.textContent = `Subtotal: ${currency.format(item.price * item.quantity)}`;
			details.append(name, price, subtotal);

			const controls = document.createElement('div');
			controls.className = 'cart-item-controls';
			const decrease = document.createElement('button');
			decrease.type = 'button';
			decrease.textContent = '-';
			decrease.setAttribute('aria-label', `Remove one ${item.name}`);
			decrease.addEventListener('click', () => updateQuantity(index, -1));
			const quantity = document.createElement('span');
			quantity.textContent = String(item.quantity);
			const increase = document.createElement('button');
			increase.type = 'button';
			increase.textContent = '+';
			increase.setAttribute('aria-label', `Add one ${item.name}`);
			increase.disabled = !product || item.quantity >= product.stock;
			increase.addEventListener('click', () => updateQuantity(index, 1));
			const remove = document.createElement('button');
			remove.type = 'button';
			remove.textContent = 'Remove';
			remove.addEventListener('click', () => {
				cart.splice(index, 1);
				persistCart();
			});
			controls.append(decrease, quantity, increase, remove);
			row.append(details, controls);
			cartItemsList.append(row);
		});

		cartCount.textContent = String(itemCount);
		cartEmpty.hidden = cart.length > 0;
		cartTotal.textContent = currency.format(total);
		if (checkoutTotal) checkoutTotal.textContent = currency.format(total);
		if (checkoutButton) checkoutButton.disabled = cart.length === 0;
		products.forEach((product) => {
			const stockLabel = product.card.querySelector('.stock-status');
			if (stockLabel) {
				const remaining = remainingStock(product);
				stockLabel.textContent = !product.available ? 'Not available' : remaining > 0 ? `In stock: ${remaining}` : 'Out of stock';
				stockLabel.classList.toggle('availability-unavailable', !product.available || remaining === 0);
				stockLabel.classList.toggle('availability-available', product.available && remaining > 0);
			}
		});
	}

	function persistCart() {
		try {
			localStorage.setItem('pera-paraan-cart', JSON.stringify(cart));
		} catch (error) {
			console.error('Unable to save the cart in browser storage.', error);
			showCartNotice('Browser storage is unavailable or full. Your cart will not be saved after this visit.', true);
		}
		renderCart();
	}

	function updateQuantity(index, change) {
		if (!cart[index]) return;
		const product = products.get(cart[index].name);
		if (change > 0 && (!product || !product.available || cart[index].quantity >= product.stock)) {
			showCartNotice(`Only ${product ? product.stock - cart[index].quantity : 0} more ${cart[index].name} sticker(s) are in stock.`, true);
			return;
		}
		cart[index].quantity += change;
		if (cart[index].quantity <= 0) cart.splice(index, 1);
		persistCart();
	}

	function addProductToCart(product, quantity) {
		if (!product || !product.available) return false;
		const remaining = remainingStock(product);
		if (!Number.isInteger(quantity) || quantity < 1 || quantity > remaining) {
			showCartNotice(`Only ${remaining} ${product.name} sticker(s) remain in stock. Please lower the quantity.`, true);
			return false;
		}
		const existing = cart.find((item) => item.name === product.name);
		if (existing) {
			existing.quantity += quantity;
		} else {
			cart.push({ name: product.name, price: product.price, quantity });
		}
		persistCart();
		showCartNotice(`${quantity} × ${product.name} added to your cart.`);
		return true;
	}

	document.querySelectorAll('.product-card').forEach((card) => {
			if (card.dataset.comingSoon === 'true') return;
			const productName = card.querySelector('h2').textContent.trim();
			const product = products.get(productName);
			const productPrice = product.price;
			const productAvailable = product.available;
			if (product.discount > 0) {
				const discountLabel = document.createElement('p');
				discountLabel.className = 'discount-label';
				discountLabel.textContent = `${product.discount}% OFF`;
				const originalPriceLabel = document.createElement('p');
				originalPriceLabel.className = 'product-original-price';
				originalPriceLabel.textContent = currency.format(product.originalPrice);
				card.querySelector('.product-info').insertBefore(discountLabel, card.querySelector('.product-button'));
				card.querySelector('.product-info').insertBefore(originalPriceLabel, card.querySelector('.product-button'));
			}
			const priceLabel = document.createElement('p');
			priceLabel.className = 'product-price';
			priceLabel.textContent = currency.format(productPrice);
			const availabilityLabel = document.createElement('p');
			availabilityLabel.className = productAvailable ? 'availability-available' : 'availability-unavailable';
			availabilityLabel.classList.add('stock-status');
			availabilityLabel.textContent = productAvailable ? `In stock: ${product.stock}` : 'Not available';
			const productButton = card.querySelector('.product-button');
			card.querySelector('.product-info').insertBefore(priceLabel, productButton);
			card.querySelector('.product-info').insertBefore(availabilityLabel, productButton);

			if (itemDialog && dialogImage && dialogTitle && closeDialogButton && productButton) {
			productButton.addEventListener('click', () => {
				const image = card.querySelector('img');
				selectedProduct = product;
				dialogImage.hidden = !image;
				if (image) {
					dialogImage.src = image.src;
					dialogImage.alt = image.alt;
				}
				dialogTitle.textContent = productName;
				if (dialogCollection) dialogCollection.textContent = product.collection === 'special' ? 'Special product' : 'Course sticker';
				if (dialogDiscount) {
					dialogDiscount.hidden = product.discount <= 0;
					dialogDiscount.textContent = product.discount > 0 ? `${product.discount}% OFF` : '';
				}
				if (dialogPrice) {
					dialogPrice.replaceChildren();
					if (product.discount > 0) {
						const original = document.createElement('del');
						original.className = 'dialog-original-price';
						original.textContent = currency.format(product.originalPrice);
						dialogPrice.append(original, document.createTextNode(' '));
					}
					dialogPrice.append(document.createTextNode(currency.format(productPrice)));
				}
				if (dialogAvailability) {
					const remaining = remainingStock(product);
					dialogAvailability.textContent = !productAvailable ? 'Not available' : remaining > 0 ? `In stock: ${remaining}` : 'Out of stock';
					dialogAvailability.className = productAvailable && remaining > 0 ? 'dialog-availability availability-available' : 'dialog-availability availability-unavailable';
				}
				if (itemQuantity) {
					itemQuantity.value = '1';
					itemQuantity.max = String(remainingStock(product));
					itemQuantity.disabled = !productAvailable || remainingStock(product) < 1;
				}
				if (dialogSubtotal) dialogSubtotal.textContent = `Subtotal: ${currency.format(productPrice)}`;
				if (addToCartButton) {
					const inStock = productAvailable && remainingStock(product) > 0;
					addToCartButton.disabled = !inStock;
					addToCartButton.textContent = inStock ? 'ADD TO CART' : 'NOT AVAILABLE';
				}
				itemDialog.showModal();
			});
			}
		});

	if (itemDialog && closeDialogButton) {
		closeDialogButton.addEventListener('click', () => itemDialog.close());
		itemDialog.addEventListener('click', (event) => {
			if (event.target === itemDialog) {
				itemDialog.close();
			}
		});
	}

	if (addToCartButton) {
		addToCartButton.addEventListener('click', () => {
			const quantity = Number(itemQuantity?.value || 1);
			if (addProductToCart(selectedProduct, quantity)) itemDialog.close();
		});
	}

	if (itemQuantity) {
		itemQuantity.addEventListener('input', () => {
			const quantity = Number(itemQuantity.value);
			if (selectedProduct && Number.isInteger(quantity) && quantity > 0 && quantity <= remainingStock(selectedProduct) && dialogSubtotal) {
				dialogSubtotal.textContent = `Subtotal: ${currency.format(selectedProduct.price * quantity)}`;
			}
		});
		itemQuantity.addEventListener('change', () => {
			if (!selectedProduct) return;
			const max = remainingStock(selectedProduct);
			const value = Number(itemQuantity.value);
			if (!Number.isFinite(value) || value < 1) {
				itemQuantity.value = '1';
				if (dialogSubtotal) dialogSubtotal.textContent = `Subtotal: ${currency.format(selectedProduct.price)}`;
				return;
			}
			if (value > max) {
				showCartNotice(`Only ${max} ${selectedProduct.name} sticker(s) remain in stock. Quantity was set to the available amount.`, true);
				itemQuantity.value = String(Math.max(1, max));
			} else if (!Number.isInteger(value)) {
				itemQuantity.value = String(Math.floor(value));
			}
			const quantity = Number(itemQuantity.value);
			if (dialogSubtotal) dialogSubtotal.textContent = `Subtotal: ${currency.format(selectedProduct.price * quantity)}`;
		});
	}

	if (cartToggle && cartDialog && cartCloseButton) {
		cartToggle.addEventListener('click', () => cartDialog.showModal());
		cartCloseButton.addEventListener('click', () => cartDialog.close());
		cartDialog.addEventListener('click', (event) => {
			if (event.target === cartDialog) cartDialog.close();
		});
	}

	if (checkoutButton && checkoutDialog && cartDialog) {
		checkoutButton.addEventListener('click', () => {
			if (!cart.length) return;
			cartDialog.close();
			checkoutDialog.showModal();
		});
	}

	if (checkoutCloseButton && checkoutDialog) {
		checkoutCloseButton.addEventListener('click', () => checkoutDialog.close());
		checkoutDialog.addEventListener('click', (event) => {
			if (event.target === checkoutDialog) checkoutDialog.close();
		});
	}

	if (confirmationDialog) {
		confirmationCloseButton?.addEventListener('click', () => confirmationDialog.close());
		confirmationDoneButton?.addEventListener('click', () => confirmationDialog.close());
		confirmationDialog.addEventListener('click', (event) => {
			if (event.target === confirmationDialog) confirmationDialog.close();
		});
	}

	if (checkoutForm && checkoutDialog) {
		checkoutForm.addEventListener('submit', (event) => {
			event.preventDefault();
			if (!cart.length) return;
			const formData = new FormData(checkoutForm);
			const pickupDateValue = String(formData.get('pickupDate') || '');
			if (formData.get('fulfillment') === 'pickup' &&
				(pickupDateValue < pickupDate.min || pickupDateValue > pickupDate.max)) {
				pickupDate.setCustomValidity('Choose a pickup date from today through the next 15 days.');
				pickupDate.reportValidity();
				return;
			}
			pickupDate?.setCustomValidity('');
			const order = {
				id: `PP-${Date.now().toString(36).toUpperCase()}`,
				createdAt: new Date().toISOString(),
				customerName: formData.get('name'),
				contact: formData.get('contact'),
				fulfillment: formData.get('fulfillment'),
				pickupCampus: formData.get('fulfillment') === 'pickup' ? formData.get('pickupCampus') : '',
				pickupDate: formData.get('fulfillment') === 'pickup' ? pickupDateValue : '',
				pickupTime: formData.get('fulfillment') === 'pickup' ? formData.get('pickupTime') : '',
				notes: String(formData.get('notes') || '').trim(),
				termsAccepted: formData.get('terms') === 'on',
				items: cart.map(({ name, price, quantity }) => ({ name, price, quantity })),
				total: cart.reduce((sum, item) => sum + item.price * item.quantity, 0)
			};
			cart = [];
			persistCart();
			checkoutForm.reset();
			updatePickupFields();
			checkoutDialog.close();
			showOrderConfirmation(order);
		});
	}

	renderCart();
	if (orderHistoryRemovalFailed) {
		showCartNotice('Previous order history could not be removed from this browser.', true);
	} else if (storageReadFailed) {
		showCartNotice('Saved cart data could not be read. Your cart may appear empty.', true);
	}
	if (new URLSearchParams(window.location.search).get('checkout') === '1' && cart.length && checkoutDialog) {
		checkoutDialog.showModal();
	}
