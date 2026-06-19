// FlashQuiz - Main JavaScript

document.addEventListener('DOMContentLoaded', function() {
    // Smooth scrolling for anchor links
    document.querySelectorAll('a[href^="#"]').forEach(anchor => {
        anchor.addEventListener('click', function (e) {
            e.preventDefault();
            const target = document.querySelector(this.getAttribute('href'));
            if (target) {
                target.scrollIntoView({
                    behavior: 'smooth',
                    block: 'start'
                });
            }
        });
    });

    // Add click effect to cards
    document.querySelectorAll('.card-item, .topic-card, .card-full').forEach(card => {
        card.addEventListener('click', function(e) {
            // Don't trigger if clicking on buttons or links
            if (e.target.closest('a, button, form')) return;
            
            this.style.transform = 'translateY(-5px)';
            setTimeout(() => {
                this.style.transform = '';
            }, 200);
        });
    });

    // Auto-hide flash messages after 5 seconds
    document.querySelectorAll('.flash').forEach(flash => {
        setTimeout(() => {
            flash.style.opacity = '0';
            flash.style.height = '0';
            flash.style.padding = '0';
            flash.style.margin = '0';
        }, 5000);
    });

    // Focus first input on form pages
    const firstInput = document.querySelector('input:not([type="hidden"]), textarea');
    if (firstInput && document.activeElement !== firstInput) {
        firstInput.focus();
    }

    // Confirm deletion for forms with onsubmit
    document.querySelectorAll('form[onsubmit*="confirm"]').forEach(form => {
        form.addEventListener('submit', function(e) {
            const message = form.getAttribute('onsubmit').match(/confirm\('([^']+)'\)/);
            if (message && message[1]) {
                if (!confirm(message[1])) {
                    e.preventDefault();
                }
            }
        });
    });

    // Keyboard shortcuts
    document.addEventListener('keydown', function(e) {
        // Space or Enter to flip card in study mode
        if (document.querySelector('.study-front:not(.hidden)')) {
            if (e.code === 'Space' || e.code === 'Enter') {
                e.preventDefault();
                const flipForm = document.getElementById('flip-form');
                if (flipForm) flipForm.submit();
            }
        }

        // Number keys for rating in study mode
        if (document.querySelector('.study-back:not(.hidden)')) {
            if (e.code >= 'Digit0' && e.code <= 'Digit4') {
                const rating = parseInt(e.code.replace('Digit', ''));
                const ratingBtn = document.querySelector(`button[name="performance"][value="${rating}"]`);
                if (ratingBtn) ratingBtn.click();
            }
        }
    });

    // Add loading state to forms
    document.querySelectorAll('form').forEach(form => {
        form.addEventListener('submit', function() {
            const submitBtn = this.querySelector('button[type="submit"], input[type="submit"]');
            if (submitBtn) {
                submitBtn.disabled = true;
                submitBtn.innerHTML += ' <span class="loading">...</span>';
            }
        });
    });

    // Initialize tooltips (if any)
    const tooltipElements = document.querySelectorAll('[title]');
    tooltipElements.forEach(el => {
        el.addEventListener('mouseenter', function() {
            // Simple tooltip implementation
            const tooltip = document.createElement('div');
            tooltip.className = 'custom-tooltip';
            tooltip.textContent = this.title;
            document.body.appendChild(tooltip);
            
            const rect = this.getBoundingClientRect();
            tooltip.style.position = 'absolute';
            tooltip.style.left = rect.left + 'px';
            tooltip.style.top = (rect.top - 40) + 'px';
            tooltip.style.background = '#333';
            tooltip.style.color = '#fff';
            tooltip.style.padding = '0.5rem 1rem';
            tooltip.style.borderRadius = '4px';
            tooltip.style.fontSize = '0.85rem';
            tooltip.style.zIndex = '10000';
        });
        
        el.addEventListener('mouseleave', function() {
            const tooltip = document.querySelector('.custom-tooltip');
            if (tooltip) tooltip.remove();
        });
    });

    // Auto-submit search form on input change (optional enhancement)
    const searchInputs = document.querySelectorAll('.search-form input');
    searchInputs.forEach(input => {
        let timeout;
        input.addEventListener('input', function() {
            clearTimeout(timeout);
            timeout = setTimeout(() => {
                this.form.submit();
            }, 500);
        });
    });
});

// Utility functions
function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}
