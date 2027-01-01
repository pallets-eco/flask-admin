// What the parts of the Tabler theme that use htmx have in common: the list
// (#fa_list), the modal window and the inline editor (#editable-popover).
(function() {
    // Pickers append their dropdown to <body>, so it has to be removed separately
    function destroyPickers(parent) {
        $(':input', parent).each(function() {
            var picker = $(this).data('daterangepicker');
            if (picker) picker.remove();
            if ($(this).data('select2')) $(this).select2('destroy');
        });
    }

    window.faTabler = {destroyPickers: destroyPickers};

    function isList(target) {
        return target.id === 'fa_list';
    }

    function isFragment(target) {
        return target.id === 'editable-popover' || target.matches('.modal-content');
    }

    // The browser follows redirects before htmx sees the response
    function wasRedirected(detail) {
        var requested = new URL(detail.pathInfo.finalRequestPath, window.location.href);
        var received = new URL(detail.xhr.responseURL || requested, window.location.href);
        return requested.pathname !== received.pathname;
    }

    document.addEventListener('htmx:beforeSwap', function(event) {
        var detail = event.detail;
        if (!detail.shouldSwap) return;

        if (isList(detail.target) && detail.xhr.responseText.indexOf('id="fa_list"') === -1) {
            // Not a list, e.g. the login page of an expired session
            detail.shouldSwap = false;
            window.location.assign(detail.pathInfo.finalRequestPath);
        } else if (isFragment(detail.target) && wasRedirected(detail)) {
            // Reload, so that the login page returns to this page and not to a fragment
            detail.shouldSwap = false;
            window.location.reload();
        } else if (isList(detail.target) || isFragment(detail.target)) {
            destroyPickers(detail.target);
        }
    });

    // A failed list request falls back to what the link or form does without htmx
    ['htmx:responseError', 'htmx:sendError'].forEach(function(name) {
        document.addEventListener(name, function(event) {
            var detail = event.detail;
            if (isList(detail.target)) window.location.assign(detail.pathInfo.finalRequestPath);
        });
    });

    htmx.onLoad(function(element) {
        if (element.id === 'fa_list') {
            faForm.applyGlobalStyles(element);
            $(document).trigger('adminFormReady');  // creates the filters
            element.querySelectorAll('[data-bs-toggle="popover"]').forEach(function(toggle) {
                tabler.Popover.getOrCreateInstance(toggle);
            });
        } else if (element.closest('.modal-content')) {
            faForm.applyGlobalStyles(element);
        }
    });
})();
