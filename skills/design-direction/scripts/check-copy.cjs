'use strict';

// Inspect one final UI string per element. Never rewrite content or source data.
const unit = /(?:^|[^가-힣])(파일|레코드|문서|모드|패치|텍스처|항목|묶음|번|개|건|명|팀|매|좌석|자리|세|시간)(?:\s+|\s*[·ㆍ:|]\s*)\1(?=\s|\d|[.·ㆍ,)]|$)/u;
const action = /(?:^|\s)(켜기|끄기|이동|변경|저장|취소|복원|신청|선택|삭제)(?:\s+|\s*[·ㆍ:|]\s*)\1(?=\s|[.·ㆍ,)]|$)/u;

function checkCopy(labels) {
  if (!Array.isArray(labels)) throw new TypeError('Expected an array of UI strings');
  const hits = [];
  labels.forEach((label, index) => {
    if (typeof label !== 'string') throw new TypeError('Expected a string at ' + index);
    const value = label.normalize('NFC').replace(/\s+/gu, ' ').trim();
    const parts = value.split(/\s*[·ㆍ|]\s*/u);
    const repeat = parts.some((part, i) => i && part && part === parts[i - 1]);
    const rule = unit.test(value) ? 'unit' : action.test(value) ? 'action' : repeat ? 'phrase' : null;
    if (rule) hits.push({index, rule, label});
  });
  return hits;
}

// Pass one group whose outcomes must be distinguishable by title alone.
function checkStates(rows, instructions = {}) {
  if (!Array.isArray(rows) || !rows.length) throw new TypeError('Expected state rows');
  const seen = new Map(), hits = [];
  const id = x => typeof x === 'string' && x.trim().length > 0;
  const patterns = Object.entries(instructions);
  if (patterns.some(([cmd, pattern]) => !id(cmd) || !(pattern instanceof RegExp) ||
      pattern.global || pattern.sticky || pattern.test(''))) {
    throw new TypeError('Expected command IDs and non-empty, stateless instruction patterns');
  }
  rows.forEach(({title, enabled, primary, expected, enter, advised, visible, explicit = false,
                 expectedEnter = explicit ? null : expected}, index) => {
    if (typeof title !== 'string' || typeof explicit !== 'boolean' ||
        (explicit && expectedEnter !== null) ||
        ![primary, expected, enter, expectedEnter].every(x => x === null || id(x)) ||
        ![enabled, advised].every(xs => Array.isArray(xs) && xs.every(id))) {
      throw new TypeError('Invalid state at ' + index);
    }
    const key = title.normalize('NFC').replace(/\s+/gu, ' ').trim();
    if (!key) hits.push({index, rule: 'missing-title'});
    else if (seen.has(key)) hits.push({index, rule: 'same-title', first: seen.get(key)});
    else seen.set(key, index);
    if (primary !== expected) hits.push({index, rule: 'primary'});
    if (enter !== expectedEnter) hits.push({index, rule: 'enter'});
    for (const command of new Set([primary, enter, ...advised])) {
      if (command !== null && !enabled.includes(command)) hits.push({index, rule: 'unavailable', command});
    }
    // Check final labels and rows, even when the caller missed an imperative in advised.
    if (patterns.length || visible !== undefined) {
      if (!patterns.length || !Array.isArray(visible) || !visible.length ||
          !visible.every(text => typeof text === 'string')) {
        throw new TypeError('Supply visible strings and instruction patterns together at ' + index);
      }
      visible.forEach((text, line) => {
        const label = text.normalize('NFC').replace(/\s+/gu, ' ').trim();
        for (const [command, pattern] of patterns) {
          if (!enabled.includes(command) && pattern.test(label))
            hits.push({index, rule: 'unavailable-in-text', command, line, label});
        }
      });
    }
  });
  return hits;
}

// Key expectations by scenario before observing the UI. Collect the actual
// heading, message and table/list rows separately so missing data cannot pass.
function checkCases(plan, actual, instructions) {
  const entries = Object.entries(plan);
  if (!entries.length || !instructions || !Object.keys(instructions).length)
    throw new TypeError('Specify expected cases and instruction patterns');
  const hits = [];
  const normalize = text => text.normalize('NFC').replace(/\s+/gu, ' ').trim();
  for (const [name, {expected, expectedEnter, blocked, explicit = false, minRows = 1,
    distinctFrom = [], requireTitle, requireInfo}] of entries) {
    if (!Array.isArray(blocked) || !Number.isInteger(minRows) || minRows < 0)
      throw new TypeError('Expected blocked IDs and a non-negative row count for ' + name);
    if (!Array.isArray(distinctFrom) || distinctFrom.some(other =>
        typeof other !== 'string' || other === name || !Object.hasOwn(plan, other)))
      throw new TypeError('Compare with another planned case for ' + name);
    for (const id of blocked) {
      if (!Object.hasOwn(instructions, id)) throw new TypeError('Missing instruction pattern for ' + id);
    }
    const state = Object.hasOwn(actual, name) && actual[name];
    if (!state) { hits.push({name, rule:'missing-case'}); continue; }
    const {title, enabled, primary, enter, advised, message, rows} = state;
    if (typeof message !== 'string' || !Array.isArray(rows) ||
        rows.filter(x => typeof x === 'string' && x.trim()).length < minRows) {
      hits.push({name, rule:'missing-output'});
      continue;
    }
    for (const command of blocked) {
      if (enabled.includes(command)) hits.push({name, rule:'enabled-while-blocked', command});
    }
    const visible = [title, message, ...rows];
    const status = {title, enabled, primary, enter, advised, expected, expectedEnter, explicit, visible};
    for (const hit of checkStates([status], instructions)) hits.push({name, ...hit});
    // The command can be right even when the explanation or the specific
    // object to act on is lost. A label in a lower row cannot stand in for it.
    for (const other of distinctFrom) {
      if (Object.hasOwn(actual, other) && typeof actual[other]?.title === 'string' &&
          normalize(title) === normalize(actual[other].title))
        hits.push({name, rule:'same-title', other});
    }
    for (const [field, patterns, text] of [['title', requireTitle, title],
           ['info', requireInfo, title + '\n' + message]]) {
      if (patterns === undefined) continue;
      for (const hit of checkFeedback({[name]:patterns}, {[name]:text}))
        hits.push({...hit, field});
    }
  }
  return hits;
}

// Use only the updated feedback for a single interaction. A static hint or
// diagnostic elsewhere must not satisfy a requirement for this response.
function checkFeedback(required, actual, forbidden = {}) {
  const entries = Object.entries(required);
  if (!entries.length) throw new TypeError('Specify required feedback by case');
  if (Object.keys(forbidden).some(name => !Object.hasOwn(required, name)))
    throw new TypeError('Unknown case in forbidden feedback');
  const hits = [];
  for (const [name, patterns] of entries) {
    const stale = Object.hasOwn(forbidden, name) ? forbidden[name] : [];
    if (!Array.isArray(patterns) || !Array.isArray(stale) || !(patterns.length || stale.length) ||
        [...patterns, ...stale].some(p => !(p instanceof RegExp) || p.global || p.sticky || p.test(''))) {
      throw new TypeError('Specify non-empty stateless patterns for ' + name);
    }
    if (!Object.hasOwn(actual, name)) { hits.push({name, rule:'missing-case'}); continue; }
    const text = actual[name];
    if (typeof text !== 'string') throw new TypeError('Expected feedback text for ' + name);
    const message = text.normalize('NFC').replace(/\s+/gu, ' ').trim();
    patterns.forEach((p, index) => {
      if (!p.test(message)) hits.push({name, rule:'missing-feedback', index});
    });
    stale.forEach((p, index) => {
      if (p.test(message)) hits.push({name, rule:'stale-feedback', index});
    });
  }
  return hits;
}

// Source locations for tracing unfiltered diagnostics into visible rows.
// This intentionally reports candidates, including guarded or correct code.
if (require.main === module) {
  const [flag, ...files] = process.argv.slice(2);
  if (flag !== '--scan' || !files.length) {
    console.error('Usage: node check-copy.cjs --scan source-file ...');
    process.exitCode = 2;
  } else {
    const fs = require('node:fs');
    const diagnostic = /\b\w*(?:error|issues?|warning|message|reason|fault)\b|하세요|하십시오|해 주세요|\b(?:please|must|first)\b/i;
    for (const file of files) {
      const lines = fs.readFileSync(file, 'utf8').split(/\r?\n/);
      lines.forEach((line, index) => {
        const match = diagnostic.exec(line);
        if (!match) return;
        console.log('TRACE', file, index+1, line.slice(Math.max(0,match.index-55),match.index+112).trim());
      });
    }
    console.log('Trace these inputs through all visible rows. Test actual output with checkCases.');
  }
}

module.exports = {checkCopy, checkStates, checkCases, checkFeedback};
