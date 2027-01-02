var RedisCli = function(postUrl) {
	// Constants
	var KEY_UP = 38;
	var KEY_DOWN = 40;
	var MAX_ITEMS = 128;

	var $con = $('.console');
	var $container = $con.find('.console-container');
	var $input = $con.find('#console-input');

	var history = [];
	var historyPos = 0;

	function resizeConsole() {
		var height = $(window).height();

		var offset = $con.offset();
		$con.height(height - offset.top);
	}

	function scrollBottom() {
		$container.animate({scrollTop: $container[0].scrollHeight}, 100);
	}

	function createEntry(cmd) {
		var $entry = $('<div>').addClass('entry').appendTo($container);
		$('<div>').addClass('cmd').text(cmd).appendTo($entry);

		if ($container.find('>div').length > MAX_ITEMS)
			$container.find('>div:first-child').remove();

		scrollBottom();
		return $entry;
	}

	function addResponse($entry, response) {
		$('<div>')
			.addClass('response')
			.text(response)
			.appendTo($entry);

		scrollBottom();
	}

	function addError($entry, response) {
		$('<div>')
			.addClass('response error')
			.text(response)
			.appendTo($entry);

		scrollBottom();
	}

	function addHistory(cmd) {
		history.push(cmd);

		if (history.length > MAX_ITEMS)
			history.splice(0, 1);

		historyPos = history.length;
	}

	function sendCommand(val) {
		var $entry = createEntry('> ' + val);

		addHistory(val);

		$.ajax({
			type: 'POST',
			url: postUrl,
			data: {
				csrf_token: $('#console-form input[name="csrf_token"]').val(),
				cmd: val
			},
			success: function(response) {
				addResponse($entry, response);
			},
			error: function(xhr) {
				if (xhr.responseText) {
					addError($entry, xhr.responseText);
				} else {
					addError($entry, 'Failed to communicate with server.');
				}
			}
		});

		return false;
	}

	function submitCommand() {
		var $input = $con.find('#console-input');
		var val = $input.val().trim();
		if (!val.length)
			return false;

		sendCommand(val);

		$input.val('');
		return false;
	}

	function onKeyPress(e) {
		if (e.keyCode == KEY_UP) {
			historyPos -= 1;
			if (historyPos < 0)
				historyPos = 0;

			if (historyPos < history.length)
				$input.val(history[historyPos]);
		} else
		if (e.keyCode == KEY_DOWN) {
			historyPos += 1;

			if (historyPos >= history.length) {
				$input.val('');
				historyPos = history.length;
			} else {
				$input.val(history[historyPos]);
			}
		}
	}

	// Setup
	$con.find('form').submit(submitCommand);

	$input.keydown(onKeyPress);

	$(window).resize(resizeConsole);
	resizeConsole();

	$input.focus();

	sendCommand('ping');
};

$(function() {
	var redisCli = new RedisCli(JSON.parse($('#execute-view-data').text()));
});
