// QuickBasket Main Client JavaScript

document.addEventListener('DOMContentLoaded', () => {
    // 1. Auto-dismiss alerts after 4.5 seconds
    const alerts = document.querySelectorAll('.alert-dismissible');
    alerts.forEach(alert => {
        setTimeout(() => {
            const bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
            if (bsAlert) bsAlert.close();
        }, 4500);
    });

    // 2. Intercept AJAX Add to Cart
    document.querySelectorAll('.ajax-add-cart').forEach(form => {
        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            const btn = form.querySelector('button[type="submit"]');
            const origHtml = btn.innerHTML;
            btn.disabled = true;
            btn.innerHTML = '<span class="spinner-border spinner-border-sm" role="status"></span> Adding...';

            const formData = new FormData(form);
            try {
                const response = await fetch(form.action, {
                    method: 'POST',
                    body: formData,
                    headers: { 'X-Requested-With': 'XMLHttpRequest' }
                });

                if (response.redirected) {
                    window.location.href = response.url;
                    return;
                }

                const data = await response.json();
                if (data.success) {
                    showToast(data.message || 'Added to basket!', 'success');
                    // Update badge
                    const badge = document.getElementById('navbar-cart-count');
                    if (badge) {
                        badge.textContent = data.cart_count;
                        badge.classList.remove('d-none');
                    }
                } else {
                    showToast(data.message || 'Could not add to basket', 'danger');
                }
            } catch (err) {
                // If standard submission fallback
                form.submit();
            } finally {
                btn.disabled = false;
                btn.innerHTML = origHtml;
            }
        });
    });

    // 3. Autocomplete search box in navbar
    const searchInput = document.getElementById('nav-search-input');
    const searchResults = document.getElementById('nav-search-results');
    if (searchInput && searchResults) {
        let debounceTimer;
        searchInput.addEventListener('input', (e) => {
            clearTimeout(debounceTimer);
            const val = e.target.value.trim();
            if (val.length < 2) {
                searchResults.classList.add('d-none');
                return;
            }

            debounceTimer = setTimeout(async () => {
                try {
                    const res = await fetch(`/api/products/search?q=${encodeURIComponent(val)}`);
                    const items = await res.json();
                    if (items.length > 0) {
                        searchResults.innerHTML = items.map(p => `
                            <a href="/products/${p.product_id}" class="list-group-item list-group-item-action d-flex align-items-center gap-2 p-2">
                                <img src="${p.image_url || 'https://via.placeholder.com/40'}" style="width: 36px; height: 36px; object-fit: cover; border-radius: 4px;">
                                <div class="flex-grow-1">
                                    <div class="fw-semibold text-truncate small">${p.product_name}</div>
                                    <div class="text-success small fw-bold">₹${parseFloat(p.price).toFixed(2)}</div>
                                </div>
                            </a>
                        `).join('');
                        searchResults.classList.remove('d-none');
                    } else {
                        searchResults.innerHTML = '<div class="p-2 text-muted small text-center">No products found</div>';
                        searchResults.classList.remove('d-none');
                    }
                } catch (e) {
                    searchResults.classList.add('d-none');
                }
            }, 250);
        });

        document.addEventListener('click', (e) => {
            if (!searchInput.contains(e.target) && !searchResults.contains(e.target)) {
                searchResults.classList.add('d-none');
            }
        });
    }
});

// Toast notification helper
function showToast(message, type = 'success') {
    let container = document.getElementById('toast-container');
    if (!container) {
        container = document.createElement('div');
        container.id = 'toast-container';
        container.className = 'toast-container-custom';
        document.body.appendChild(container);
    }

    const toastId = 'toast-' + Date.now();
    const bgClass = type === 'success' ? 'bg-success text-white' : type === 'danger' ? 'bg-danger text-white' : 'bg-dark text-white';
    const icon = type === 'success' ? 'fa-check-circle' : type === 'danger' ? 'fa-circle-xmark' : 'fa-info-circle';

    const toastHtml = `
        <div id="${toastId}" class="toast align-items-center ${bgClass} border-0 shadow-lg" role="alert" aria-live="assertive" aria-atomic="true">
            <div class="d-flex">
                <div class="toast-body d-flex align-items-center gap-2">
                    <i class="fa-solid ${icon}"></i>
                    <span>${message}</span>
                </div>
                <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
            </div>
        </div>
    `;

    container.insertAdjacentHTML('beforeend', toastHtml);
    const toastEl = document.getElementById(toastId);
    const bsToast = new bootstrap.Toast(toastEl, { delay: 3500 });
    bsToast.show();
    toastEl.addEventListener('hidden.bs.toast', () => toastEl.remove());
}
