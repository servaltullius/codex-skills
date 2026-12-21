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

module.exports = {checkCopy};
