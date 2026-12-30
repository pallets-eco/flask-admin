var AdminModelActions = function(actionErrorMessage, actionConfirmations) {
    // batch actions helpers
    this.execute = function(name) {
        var selected = $('input.action-checkbox:checked').length;

        if (selected === 0) {
            alert(actionErrorMessage);
            return false;
        }

        var msg = actionConfirmations[name];

        if (!!msg)
            if (!confirm(msg))
                return false;

        // Update hidden form and submit it
        var form = $('#action_form');
        $('#action', form).val(name);

        $('input.action-checkbox', form).remove();
        $('input.action-checkbox:checked').each(function() {
            form.append($(this).clone());
        });

        form.submit();

        return false;
    };

    // Delegated, because the Tabler theme replaces the list without reloading the page
    $(document).on('change', '.action-rowtoggle', function() {
        $('input.action-checkbox').prop('checked', this.checked);
    });

    $(document).on('change', 'input.action-checkbox', function() {
        var allInputsChecked = $('input.action-checkbox:not(:checked)').length === 0;
        $('.action-rowtoggle').prop('checked', allInputsChecked);
    });
};
var modelActions = new AdminModelActions(JSON.parse($('#message-data').text()), JSON.parse($('#actions-confirmation-data').text()));
