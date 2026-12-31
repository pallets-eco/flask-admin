// Bulk actions. The checkboxes of the rows and the buttons of the actions belong to
// #action_form through their `form` attribute, so the browser submits it. It isn't an
// htmx request, because an action may return anything, such as a file to download.
(function() {
    var emptyMessage = document.currentScript.dataset.emptyMessage;

    document.addEventListener('submit', function(event) {
        if (event.target.id !== 'action_form') return;
        var confirmation = event.submitter && event.submitter.dataset.confirm;
        if (!new FormData(event.target).has('rowid')) {
            alert(emptyMessage);
            event.preventDefault();
        } else if (confirmation && !confirm(confirmation)) {
            event.preventDefault();
        }
    });

    document.addEventListener('change', function(event) {
        var rows = Array.from(document.querySelectorAll('.action-checkbox'));
        if (event.target.matches('.action-rowtoggle')) {
            rows.forEach(function(row) { row.checked = event.target.checked; });
        } else if (event.target.matches('.action-checkbox')) {
            document.querySelector('.action-rowtoggle').checked = rows.every(function(row) {
                return row.checked;
            });
        }
    });
})();
