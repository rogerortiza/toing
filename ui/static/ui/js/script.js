document.addEventListener('DOMContentLoaded', () => {
    // Navbar scroll effect
    const navbar = document.querySelector('.navbar');

    window.addEventListener('scroll', () => {
        if (window.scrollY > 50) {
            navbar.classList.add('scrolled');
        } else {
            navbar.classList.remove('scrolled');
        }
    });

    // Mobile menu placeholder functionality
    const menuToggle = document.querySelector('.menu-toggle');
    menuToggle.addEventListener('click', () => {
        alert('Menu will open here');
    });

    // Intersection observer for scroll animations
    const observerOptions = {
        root: null,
        rootMargin: '0px',
        threshold: 0.15
    };

    const observer = new IntersectionObserver((entries, observer) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('visible');
                observer.unobserve(entry.target);
            }
        });
    }, observerOptions);

    document.querySelectorAll('.fade-up').forEach((el) => {
        // Elements in hero section can animate immediately
        if (el.closest('.hero')) {
            setTimeout(() => {
                el.classList.add('visible');
            }, 100);
        } else {
            observer.observe(el);
        }
    });

    // Theme Toggle Logic
    const themeToggle = document.getElementById('theme-toggle');
    if (themeToggle) {
        const themeIcon = themeToggle.querySelector('i');

        // Check for saved theme preference or use system preference
        const savedTheme = localStorage.getItem('toing_theme');

        // Set initial theme on load
        if (savedTheme === 'light') {
            document.documentElement.setAttribute('data-theme', 'light');
            if (themeIcon) {
                themeIcon.classList.replace('ph-moon', 'ph-sun');
            }
        }

        themeToggle.addEventListener('click', () => {
            const currentTheme = document.documentElement.getAttribute('data-theme');
            if (currentTheme === 'light') {
                document.documentElement.removeAttribute('data-theme');
                localStorage.setItem('toing_theme', 'dark');
                if (themeIcon) themeIcon.classList.replace('ph-sun', 'ph-moon');
            } else {
                document.documentElement.setAttribute('data-theme', 'light');
                localStorage.setItem('toing_theme', 'light');
                if (themeIcon) themeIcon.classList.replace('ph-moon', 'ph-sun');
            }
        });
    }

    // Mockup Interactivity (Tabs)
    const mockupBtns = document.querySelectorAll('.use-case-btn');
    const mockupBodies = document.querySelectorAll('.mockup-body');

    mockupBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            // Remove active from all
            mockupBtns.forEach(b => b.classList.remove('active'));
            mockupBodies.forEach(b => b.style.display = 'none');

            // Add active to current
            btn.classList.add('active');

            // Show corresponding chat
            const targetId = btn.getAttribute('data-chat');
            const targetBody = document.getElementById(targetId);
            if (targetBody) {
                targetBody.style.display = 'flex';
                // Reset simple animation
                targetBody.style.opacity = '0';
                setTimeout(() => {
                    targetBody.style.transition = 'opacity 0.3s ease';
                    targetBody.style.opacity = '1';
                }, 10);
            }
        });
    });
});
