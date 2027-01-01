// Modal windows. htmx loads their content and keeps a form with errors in the
// modal, see `add_modal_button` and `form_tag` in lib.html.
(function() {
    // Don't show the previous content while the new one loads
    document.addEventListener('show.bs.modal', function(event) {
        var content = event.target.querySelector('.modal-content');
        if (!content || !event.target.dataset.serverError) return;
        faTabler.destroyPickers(content);
        content.replaceChildren();
    });

    function showError(content, message) {
        var alert = content.querySelector('.modal-error');
        if (!alert) {
            alert = document.createElement('div');
            alert.className = 'modal-error alert alert-danger m-3';
            alert.setAttribute('role', 'alert');
            content.prepend(alert);
        }
        alert.textContent = message;
    }

    function reportError(name, key) {
        document.addEventListener(name, function(event) {
            var modal = event.detail.target.matches('.modal-content') && event.detail.target.closest('.modal');
            if (modal) showError(event.detail.target, modal.dataset[key]);
        });
    }

    reportError('htmx:responseError', 'serverError');
    reportError('htmx:sendError', 'networkError');

    // Filter the rows of the details modal
    $(document).on('keyup', '.modal #fa_filter', function() {
        var text = this.value.toLowerCase();
        $(this).closest('.modal').find('.searchable tr').each(function() {
            $(this).toggle($(this).text().toLowerCase().indexOf(text) !== -1);
        });
    });
})();
