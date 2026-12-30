// Inline editing in the list view (column_editable_list).
//
// HTMX loads the edit form into the shared #editable-popover container and swaps
// the server's response. This file only does what markup can't: positioning,
// focus, closing the popover and reporting failed requests.
(function() {
    var container = document.getElementById('editable-popover');
    if (!container || !window.htmx) return;

    // Widgets that render their dropdown outside of the popover
    var PICKERS = '.daterangepicker, .select2-drop, .select2-drop-mask';

    // Table cell the popover belongs to
    function getCell() {
        var popover = container.firstElementChild;
        return popover && document.getElementById(popover.dataset.cell);
    }

    function isSaving() {
        return !!container.querySelector('form.htmx-request');
    }

    function focusCell(cell) {
        var button = cell && cell.querySelector('.editable-cell');
        if (button) button.focus();
    }

    function position() {
        var popover = container.firstElementChild;
        var cell = getCell();
        if (!popover || !cell) return;
        var rect = cell.getBoundingClientRect();
        var maxLeft = document.documentElement.clientWidth - popover.offsetWidth - 8;
        popover.style.left = Math.max(8, Math.min(rect.left, maxLeft)) + 'px';
        // Above the cell when there is no room below it
        var top = rect.bottom + 8;
        var above = rect.top - popover.offsetHeight - 8;
        var isAbove = top + popover.offsetHeight > window.innerHeight && above >= 0;
        popover.style.top = (isAbove ? above : top) + 'px';
        popover.classList.toggle('editable-popover-above', isAbove);
    }

    // Keep the popover while saving, so that errors have a place to go
    function close(restoreFocus) {
        // An editor that is still loading must not open anymore
        if (document.querySelector('.editable-cell.htmx-request')) {
            htmx.trigger(container, 'htmx:abort');  // hx-sync keeps the request there
        }
        if (!container.firstElementChild || isSaving()) return;
        var cell = getCell();
        faTabler.destroyPickers(container);
        container.replaceChildren();
        if (restoreFocus) focusCell(cell);
    }

    function showError(elt, message) {
        var popover = container.firstElementChild;
        if (!container.contains(elt)) {
            // The form itself could not be loaded
            faTabler.destroyPickers(container);
            popover = document.createElement('div');
            popover.className = 'editable-popover';
            popover.dataset.cell = elt.closest('td').id;
            container.replaceChildren(popover);
        }
        var error = popover.querySelector('.editable-popover-error');
        if (!error) {
            error = document.createElement('div');
            error.className = 'editable-popover-error text-danger';
            error.setAttribute('role', 'alert');
            popover.appendChild(error);
        }
        error.textContent = message;
        position();
    }

    function isEditableRequest(elt) {
        return !!elt && (container.contains(elt) || elt.matches('.editable-cell'));
    }

    // Client errors carry a message for the user (e.g. an expired CSRF token),
    // while server errors may be a debugger or proxy page
    function getErrorMessage(xhr) {
        var message = '';
        if (xhr.status < 500) {
            var body = new DOMParser().parseFromString(xhr.responseText, 'text/html').body;
            message = (body.querySelector('p') || body).textContent.trim().slice(0, 200);
        }
        return message || container.dataset.serverError;
    }

    document.addEventListener('htmx:beforeRequest', function(event) {
        if (event.detail.elt.matches('.editable-cell') && isSaving()) {
            event.preventDefault();
        }
    });

    var editedCell = null;

    container.addEventListener('htmx:beforeSwap', function(event) {
        if (event.detail.target !== container || !event.detail.shouldSwap) return;
        editedCell = getCell();
    });

    container.addEventListener('htmx:afterSwap', function(event) {
        if (event.detail.target !== container) return;
        if (!container.firstElementChild) {
            // Saved: the cell was updated with an out-of-band swap
            focusCell(editedCell);
            return;
        }
        faForm.applyGlobalStyles(container);
        position();
        var input = container.querySelector('input:not([type="hidden"]), select, textarea');
        if (input) input.focus();
    });

    // The list template was customized and its cells have no id to swap into
    document.addEventListener('htmx:oobErrorNoTarget', function(event) {
        if (event.detail.content.querySelector('.editable-cell')) window.location.reload();
    });

    document.addEventListener('htmx:responseError', function(event) {
        if (isEditableRequest(event.detail.elt)) {
            showError(event.detail.elt, getErrorMessage(event.detail.xhr));
        }
    });

    ['htmx:sendError', 'htmx:timeout'].forEach(function(name) {
        document.addEventListener(name, function(event) {
            if (isEditableRequest(event.detail.elt)) {
                showError(event.detail.elt, container.dataset.networkError);
            }
        });
    });

    document.addEventListener('keydown', function(event) {
        if (event.key === 'Escape') close(true);
    });

    document.addEventListener('click', function(event) {
        if (event.target.closest('.editable-popover-cancel')) {
            close(true);
            return;
        }
        if (event.target.closest('.editable-cell')) return;  // replaces the editor
        // Pickers re-render while handling the click, so event.target may already
        // be detached. The composed path still has its original ancestors.
        var inside = event.composedPath().some(function(node) {
            return node === container || (node.matches && node.matches(PICKERS));
        });
        if (!inside) close(false);
    });

    // Capture, to also follow scrolling of the responsive table wrapper
    window.addEventListener('scroll', position, {capture: true, passive: true});
    window.addEventListener('resize', position);
})();
