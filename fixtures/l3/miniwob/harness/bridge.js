/* Accessible semantics and a one-shot submission hook; no solver runs here. */
(function () {
  'use strict';
  var params = new URLSearchParams(location.search);
  var identity = {task_id: params.get('task_id'), seed: params.get('seed'), session: params.get('session')};
  var env = location.pathname.split('/').pop().replace('.html', '');
  var lastClick = null, sent = false;
  function text(selector, parent) {
    var node = (parent || document).querySelector(selector);
    return node ? node.textContent.trim() : '';
  }
  function annotate(node, role, name, action) {
    if (!node) return;
    if (role && node.getAttribute('role') !== role) node.setAttribute('role', role);
    if (name && node.getAttribute('aria-label') !== name) node.setAttribute('aria-label', name);
    if (action) node.dataset.l3Action = JSON.stringify(action);
    if (role === 'button' || role === 'link' || role === 'slider' || role === 'option') {
      if (!node.hasAttribute('tabindex')) node.setAttribute('tabindex', '0');
    }
  }
  function labels() {
    var fields = {
      'flight-from': 'From', 'flight-to': 'To', datepicker: 'Date',
      'search-text': 'Search query', 'search-input': 'Search inbox',
      'reply-text': 'Reply message', 'forward-text': 'Forward message',
      'terminal-target': 'Terminal command', username: 'Username', password: 'Password',
      tt: 'Date', dropdown: 'Height'
    };
    Object.keys(fields).forEach(function (id) {
      var node = document.getElementById(id);
      if (node) annotate(node, id === 'dropdown' ? null : 'textbox', fields[id]);
    });
    // The upstream terminal's 1px transparent keyboard proxy is not a usable
    // pointer target. Place it over the visible command row, retaining the
    // native input and the original command-buffer/Enter handlers.
    if (env === 'terminal') {
      var command = document.getElementById('terminal-target');
      var buffer = document.getElementById('active-input');
      if (command && buffer && command.parentElement !== buffer.parentElement) {
        buffer.parentElement.classList.add('l3-terminal-prompt');
        buffer.parentElement.appendChild(command);
      }
    }
    document.querySelectorAll('.forward-sender').forEach(function (n) { annotate(n, 'textbox', 'Forward to'); });
    document.querySelectorAll('#area input[type=radio]').forEach(function (n, i) { annotate(n, null, 'Radio ' + (i + 1)); });
    document.querySelectorAll('#area input[type=checkbox]').forEach(function (n, i) { annotate(n, null, 'Checkbox ' + (i + 1)); });
    document.querySelectorAll('#area input[id^=input-]').forEach(function (n, i) { annotate(n, 'textbox', 'Textbox ' + (i + 1)); });
    annotate(document.querySelector('#slider .ui-slider-handle'), 'slider', 'Value');
    document.querySelectorAll('.selectric').forEach(function (n) { annotate(n, 'button', 'Choose height'); });
    // Selectric's clipped backing select remains in Chrome's AX tree unless
    // explicitly hidden. Expose the visible widget and its real option items.
    document.querySelectorAll('.selectric-hide-select select, .selectric-input').forEach(function (n) { n.setAttribute('aria-hidden', 'true'); });
    document.querySelectorAll('.selectric-items ul').forEach(function (n) { annotate(n, 'listbox', 'Height options'); });
    document.querySelectorAll('.selectric-items li').forEach(function (n) { annotate(n, 'option', n.textContent.trim()); });
    document.querySelectorAll('.ui-autocomplete').forEach(function (n) { annotate(n, 'listbox', 'Suggestions'); });
    document.querySelectorAll('.ui-autocomplete .ui-menu-item').forEach(function (n) { annotate(n, 'option', n.textContent.trim()); });
    document.querySelectorAll('.ui-datepicker-prev, .ui-datepicker-next').forEach(function (n) {
      annotate(n, 'button', n.classList.contains('ui-datepicker-prev') ? 'Previous month' : 'Next month');
    });
    document.querySelectorAll('.ui-datepicker-calendar a').forEach(function (n) {
      var cell = n.parentElement;
      annotate(n, 'link', String(Number(cell.dataset.month) + 1).padStart(2, '0') + '/' +
        n.textContent.padStart(2, '0') + '/' + cell.dataset.year);
    });
    document.querySelectorAll('.alink').forEach(function (n) { annotate(n, 'link', n.textContent.trim(), {kind: 'tab-link', text: n.textContent.trim()}); });
    document.querySelectorAll('.ui-tabs-nav [role=tab]').forEach(function (n) { annotate(n, null, null, {kind: 'tab', name: text('a', n)}); });
    document.querySelectorAll('.search-title').forEach(function (n) {
      annotate(n, null, n.textContent.trim(), {kind: 'search', index: Number(n.dataset.result)});
    });
    document.querySelectorAll('.flight').forEach(function (n, i) {
      var price = n.querySelector('.flight-price');
      annotate(price, null, price.textContent.trim() + ' (flight ' + (i + 1) + ')',
        {kind: 'flight', index: i, price: Number(price.dataset.price), duration: Number(n.querySelector('.time-duration').dataset.duration)});
    });
    document.querySelectorAll('.email-thread').forEach(function (n) {
      annotate(n, 'button', 'Open email ' + (Number(n.dataset.index) + 1) + ' from ' + text('.email-sender', n),
        {kind: 'open-email', index: Number(n.dataset.index)});
    });
    document.querySelectorAll('.email-actions .trash, .email-actions .star').forEach(function (n) {
      var thread = n.closest('.email-thread') || n.closest('#email');
      var sender = text('.email-sender', thread);
      var action = n.classList.contains('trash') ? 'delete' : 'important';
      annotate(n, 'button', (action === 'delete' ? 'Delete' : 'Star') + ' email from ' + sender,
        {kind: 'email', action: action, sender: sender});
    });
    var emailButtons = {'open-search': 'Search inbox', 'search-cancel': 'Close search',
      'close-email': 'Back to inbox', 'close-reply': 'Cancel reply', 'close-forward': 'Cancel forward',
      'send-reply': 'Send reply', 'send-forward': 'Send forward'};
    Object.keys(emailButtons).forEach(function (id) {
      annotate(document.getElementById(id), 'button', emailButtons[id],
        id === 'send-reply' || id === 'send-forward' ? {kind: 'email', action: id.slice(5)} : null);
    });
    document.querySelectorAll('.email-reply, .email-forward').forEach(function (n) {
      annotate(n, 'button', n.classList.contains('email-reply') ? 'Reply' : 'Forward');
    });
    document.querySelectorAll('.media').forEach(function (post, i) {
      var user = text('.username', post);
      post.querySelectorAll('.controls > span, .controls .more, .controls li').forEach(function (n) {
        var action = n.className;
        if (!action || action === 'hide') return;
        var names = {reply: 'Reply', retweet: 'Retweet', like: 'Like', share: env === 'social-media' ? 'Share via DM' : 'Share',
          more: 'More', copy: 'Copy link to Tweet', embed: 'Embed Tweet', 'menu-user': 'Mute', 'block-user': 'Block', report: 'Report'};
        if (names[action]) annotate(n, 'button', names[action] + ' post ' + (i + 1) + ' by ' + user,
          {kind: 'social', action: action, user: user, index: i});
      });
    });
    document.querySelectorAll('.food-item').forEach(function (item) {
      var name = text('.item-name', item);
      annotate(item.querySelector('.add'), 'button', 'Add ' + name);
      annotate(item.querySelector('.remove'), 'button', 'Remove ' + name);
    });
    annotate(document.getElementById('sync-task-cover'), 'button', 'Start episode');
  }
  function snapshot() {
    var fields = {}, checked = [];
    document.querySelectorAll('input, textarea, select').forEach(function (n) {
      if (n.type === 'checkbox' || n.type === 'radio') {
        if (n.checked) checked.push(n.id || 'radio-' + n.value);
      } else fields[n.id || n.className] = n.value;
    });
    var social = [], food = {};
    document.querySelectorAll('.media .active').forEach(function (n) {
      if (n.dataset.l3Action) social.push(JSON.parse(n.dataset.l3Action));
    });
    document.querySelectorAll('.food-item').forEach(function (n) { food[n.dataset.id] = Number(n.dataset.quantity); });
    return {clicked: lastClick, fields: fields, checked: checked, social: social, food: food,
      slider: document.getElementById('slider') ? $('#slider').slider('value') : null,
      email: {sender: text('#email .email-sender'), body: text('#email .email-body'), subject: text('#email .email-subject')},
      files: env === 'terminal' ? currentFiles.slice() : null};
  }
  document.addEventListener('click', function (e) {
    var n = e.target.closest('[data-l3-action]') || e.target.closest('button,[role=button],[role=tab],a');
    if (n) lastClick = n.dataset.l3Action ? JSON.parse(n.dataset.l3Action) : {role: n.getAttribute('role') || n.tagName.toLowerCase(), name: n.getAttribute('aria-label') || n.textContent.trim()};
  }, true);
  // The upstream terminal consumes keydown rather than normal input events.
  // Make native fill/paste update its visible command buffer as typing does.
  document.addEventListener('input', function (e) {
    if (env === 'terminal' && e.target.id === 'terminal-target') {
      // Native typing already appended this character in upstream keydown.
      // Only bulk fill/paste needs to replace the displayed command buffer.
      if (e.inputType === 'insertText' && typeof e.data === 'string' && e.data.length === 1) return;
      document.getElementById('active-input').textContent = e.target.value;
    }
  });
  var start = core.startEpisodeReal;
  core.startEpisodeReal = function () {
    if (sent) return;
    LexbenchFreeze.taskRandom = LexbenchFreeze.random(identity.seed);
    if (window.jQuery) $.fx.off = true; // fixed wall clock must not stall jQuery animations
    start();
    // Keep real deadlines and timer-based interactions; allow long role-driven chains.
    clearTimeout(core.EP_TIMER);
    core.EP_TIMER = setTimeout(function () { core.endEpisode(-1, false, 'harness deadline'); }, 120000);
    labels();
  };
  var end = core.endEpisode;
  core.endEpisode = function (reward, proportional, reason) {
    if (sent || core.EP_TIMER === null) return;
    var submission = snapshot();
    end(reward, proportional, reason);
    sent = true;
    var payload = Object.assign({}, identity, {env: env, submission: submission,
      miniwob_reward: {raw: WOB_RAW_REWARD_GLOBAL, reward: WOB_REWARD_GLOBAL, reason: WOB_REWARD_REASON}});
    window.lexbenchOutcome = fetch('/__l3__/miniwob/outcome?session=' + encodeURIComponent(identity.session), {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
    }).then(function (r) { if (!r.ok) throw new Error('Outcome HTTP ' + r.status); return r.json(); })
      .then(function (result) {
        window.lexbenchServerResult = result;
        // The oracle observes this only after the server has stored the receipt.
        // The acknowledgement means delivered; only the server grades success.
        var status = document.createElement('div');
        annotate(status, 'status', 'Outcome recorded');
        status.textContent = 'Outcome recorded';
        document.body.appendChild(status);
        return result;
      }).catch(function (error) {
        window.lexbenchOutcomeError = String(error);
      });
  };
  var observer = new MutationObserver(labels);
  document.addEventListener('DOMContentLoaded', function () {
    observer.observe(document.body, {subtree: true, childList: true});
    labels();
  });
})();
