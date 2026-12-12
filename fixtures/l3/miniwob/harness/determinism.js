/* Lexbench content harness. Upstream sources are unmodified. */
(function (root) {
  'use strict';
  var api = {
    epochMs: 1480550400000, // 2016-12-01T00:00:00Z
    random: function (seed) {
      var state = Number(seed) >>> 0;
      return function () {
        state = (state + 0x6D2B79F5) >>> 0;
        var n = Math.imul(state ^ (state >>> 15), state | 1);
        n ^= n + Math.imul(n ^ (n >>> 7), n | 61);
        return ((n ^ (n >>> 14)) >>> 0) / 4294967296;
      };
    },
    freezeDate: function (NativeDate) {
      function parse(value) {
        var match = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(String(value));
        return match ? NativeDate.UTC(+match[3], +match[1] - 1, +match[2]) : NativeDate.parse(value);
      }
      function FrozenDate() {
        var args = Array.prototype.slice.call(arguments);
        if (!(this instanceof FrozenDate)) return new FrozenDate().toString();
        if (args.length > 1) args = [NativeDate.UTC.apply(NativeDate, args)];
        else if (typeof args[0] === 'string') args = [parse(args[0])];
        return Reflect.construct(NativeDate, args.length ? args : [api.epochMs], FrozenDate);
      }
      FrozenDate.prototype = Object.create(NativeDate.prototype);
      FrozenDate.prototype.constructor = FrozenDate;
      FrozenDate.now = function () { return api.epochMs; };
      FrozenDate.UTC = NativeDate.UTC;
      FrozenDate.parse = parse;
      // The fixture has one calendar, independent of the browser host timezone.
      ['FullYear', 'Month', 'Date', 'Day', 'Hours', 'Minutes', 'Seconds', 'Milliseconds'].forEach(function (part) {
        FrozenDate.prototype['get' + part] = NativeDate.prototype['getUTC' + part];
        if (part !== 'Day') FrozenDate.prototype['set' + part] = NativeDate.prototype['setUTC' + part];
      });
      FrozenDate.prototype.getTimezoneOffset = function () { return 0; };
      ['toLocaleDateString', 'toLocaleTimeString', 'toLocaleString'].forEach(function (method) {
        FrozenDate.prototype[method] = function (locale, options) {
          return NativeDate.prototype[method].call(this, locale || 'en-US', Object.assign({}, options, {timeZone: 'UTC'}));
        };
      });
      FrozenDate.prototype.toDateString = function () {
        return ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][this.getUTCDay()] + ' ' +
          ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][this.getUTCMonth()] + ' ' +
          String(this.getUTCDate()).padStart(2, '0') + ' ' + this.getUTCFullYear();
      };
      FrozenDate.prototype.toTimeString = function () {
        return [this.getUTCHours(), this.getUTCMinutes(), this.getUTCSeconds()].map(function (n) { return String(n).padStart(2, '0'); }).join(':') + ' GMT+0000 (UTC)';
      };
      FrozenDate.prototype.toString = function () { return this.toDateString() + ' ' + this.toTimeString(); };
      return FrozenDate;
    }
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else {
    root.LexbenchFreeze = api;
    var seed = new URLSearchParams(location.search).get('seed');
    if (!/^\d+$/.test(seed || '')) throw new Error('A fixed numeric seed is required');
    root.Date = api.freezeDate(root.Date);
    // Application scripts use this stream explicitly. Libraries retain native
    // Math.random, including Sizzle's selector fallback and jQuery UI widgets.
    api.taskRandom = api.random(seed);
  }
})(typeof window === 'undefined' ? globalThis : window);
