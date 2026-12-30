/*
Tabler theme switcher for Flask-Admin.

Applies the user's light/dark choice as `data-bs-theme` on `<html>` and persists
it in localStorage, so the choice survives navigation. Elements with a
`data-fa-theme` attribute switch to that theme.
*/
(function() {
    'use strict';

    var STORAGE_KEY = 'fa-tabler-theme';

    function applyTheme(theme) {
        document.documentElement.setAttribute('data-bs-theme', theme);
    }

    function savedTheme() {
        try {
            return window.localStorage.getItem(STORAGE_KEY);
        } catch (e) {
            return null;  // storage unavailable (e.g. private mode)
        }
    }

    applyTheme(savedTheme() === 'dark' ? 'dark' : 'light');

    document.addEventListener('click', function(event) {
        var button = event.target.closest('[data-fa-theme]');
        if (!button) return;
        applyTheme(button.dataset.faTheme);
        try {
            window.localStorage.setItem(STORAGE_KEY, button.dataset.faTheme);
        } catch (e) {
            /* the theme still applies to this page */
        }
    });
})();
