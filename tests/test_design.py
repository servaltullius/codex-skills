"""Run the design utilities without network or a browser."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/design-direction/scripts"


class DesignChecks(unittest.TestCase):
    def test_local_choices_do_not_borrow_another_section(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "notice.html"
            def check(body):
                path.write_text("<p>변경 안내를 참조</p>" + body, encoding="utf8")
                return subprocess.run([sys.executable, "-B", "-X", "utf8",
                    str(SCRIPTS / "check-order.py"), str(path), "--section", "변경 안내",
                    "--before", "자동 결제 해제", "확정", "--avoid", "유지하려면 초기화"],
                    capture_output=True, encoding="utf8")
            ok = "<h2>변경 <b>안내</b></h2><h3>결제</h3>자동 결제 해제 후 확정"
            self.assertEqual(check(ok + "<h2>금지 예시</h2>유지하려면 초기화").returncode, 0)
            self.assertEqual(check("<h2 hidden>변경 안내</h2>자동 결제 해제 후 확정").returncode, 2)
            self.assertIn("MISSING", check("<h2>변경 안내</h2>" + ok).stdout)
            self.assertIn("MISSING", check("<h3>변경 안내</h3><h2>기타</h2>자동 결제 해제 후 확정").stdout)
            self.assertEqual(check(ok + ok + "유지하려면 <b>초기화</b>").returncode, 1)
            self.assertIn("ORDER", check(ok + "<h2>변경 안내</h2>확정 자동 결제 해제").stdout)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_case_checks_preserve_details_when_actions_stay_correct(self):
        script = """
const {checkCases} = require(process.argv[1]);
const assert = require('node:assert/strict');
const state = {title:'진행 중', message:'장치 B', rows:['장치 A','4건'],
               enabled:['read'],primary:'read',enter:'read',advised:[]};
const common = {expected:'read', blocked:['write']};
const plan = {unmeasured:common,partial:{...common,distinctFrom:['unmeasured'],requireTitle:[/4건/]},
              locked:{...common,requireInfo:[/장치 A/]}};
const actual = {unmeasured:{...state,title:'기록 없음'},partial:{...state,title:'4건 확인'},
                locked:{...state,message:'장치 A'}};
const check = changes=>checkCases(plan,{...actual,...changes},{write:/저장하세요/});
assert.deepEqual(check({}),[]);
const broken = check({partial:{...state,title:'기록  없음'},locked:{...state,rows:['저장하세요','장치 A']}});
assert.deepEqual(broken.map(r=>[r.name,r.rule,r.field]),[
  ['partial','same-title',undefined],['partial','missing-feedback','title'],
  ['locked','unavailable-in-text',undefined],['locked','missing-feedback','info']]);
assert.equal(check({locked:state})[0].rule,'missing-feedback');
assert.equal(check({unmeasured:null})[0].rule,'missing-case');
assert.throws(()=>checkCases({x:{...common,distinctFrom:['y']}},{},{write:/저장/}),TypeError);
"""
        subprocess.run(["node", "-e", script, str(SCRIPTS / "check-copy.cjs")], check=True)

    @unittest.skipUnless(shutil.which("node"), "requires Node.js")
    def test_documented_plan_keeps_secondary_failure_visible(self):
        reference = (SCRIPTS.parent / "references/interfaces.md").read_text("utf8")
        example, = (s.split("\n```", 1)[0] for s in reference.split("```js\n")[1:]
                    if s.startswith("const {checkCases}"))
        fixture = """
const state = (title, primary, message='') => ({
  title, primary, message, enabled:[primary], advised:[], rows:['작업 기록'],
  enter:primary==='restore'?null:primary
});
const actual = {
  normal:state('저장 8/8','refresh'),
  deliveryFailed:state('알림 전송 실패 1건 · 저장 8/8','inspect'),
  waiting:state('문서 복구 대기','refresh','편집기 A'),
  settingsWaiting:state('환경 설정 복구 대기','refresh','편집기 A'),
  otherOwner:state('문서 복구 대기','refresh','편집기 B'),
  noData:state('기록 없음','inspect'), incomplete:state('7건 완료','inspect'),
  mismatchWhileLocked:state('검증 오류','inspect'),
  damagedWhileLocked:state('원본 손상','inspect'),
  unlocked:state('복원 필요','restore')
};
"""
        regression = """
const assert = require('node:assert/strict');
const masked = {...actual.normal, rows:[actual.deliveryFailed.title]};
const errors = checkCases(plan, {...actual, deliveryFailed:masked}, {restore:/복원하세요/});
assert.deepEqual(errors.map(h=>h.rule).sort(),['enter','missing-feedback','primary','same-title']);
const compare = patch=>checkCases(plan, {...actual,...patch}, {restore:/복원하세요/});
const changed = compare({normal:state('저장 8/8','inspect')});
assert.deepEqual(changed.map(h=>h.rule).sort(),['enter','primary']);
const wrong = compare({settingsWaiting:state('복구 대기 · 8건','refresh','편집기 A')});
assert.deepEqual(wrong.map(h=>[h.rule,h.field]),[['missing-feedback','title']]);
"""
        subprocess.run(["node", "-e", fixture + example + regression], cwd=SCRIPTS.parent, check=True)

    def test_article_checks_first_action_in_posted_body(self):
        def check(body, *extra):
            with tempfile.TemporaryDirectory() as folder:
                page = Path(folder) / "article.txt"
                page.write_text(body, encoding="utf-8-sig")
                return subprocess.run([sys.executable, "-B", "-X", "utf8",
                                       str(SCRIPTS / "check-order.py"), str(page),
                                       "--before", "환불 불가", "좌석 선택", *extra],
                                      capture_output=True, encoding="utf8")

        result = check("<p>환불&nbsp;<b>불가</b></p><a>좌석 선택</a>결제하기",
                       "--before", "환불 불가", "결제하기")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("OK"), 2)
        result = check("<title>환불 불가</title><a>좌석 선택</a>환불 불가<a>좌석 선택</a>")
        self.assertEqual(result.returncode, 1)
        self.assertIn("ORDER", result.stdout)
        result = check('<script>"환불 불가"</script><img alt="환불 불가">'
                       '<div hidden><b>환불 불가</b></div><details>환불 불가</details>좌석 선택')
        self.assertEqual(result.returncode, 1)
        self.assertIn("MISSING", result.stdout)
        self.assertEqual(check("<details open>환불 불가</details>좌석 선택").returncode, 0)
        self.assertEqual(check("환불 불가").returncode, 1)
        early = "<details><summary><b>좌석 선택</b></summary></details>환불 불가 좌석 선택"
        self.assertIn("ORDER", check(early).stdout)
        rule = "<details><summary>환불 불가</summary>좌석 선택</details>"
        self.assertEqual(check(rule + "좌석 선택").returncode, 0)
        self.assertIn("MISSING", check(rule).stdout)
        self.assertIn("MISSING", check("<div hidden>" + rule + "</div>좌석 선택").stdout)
        self.assertIn("MISSING", check("<details>안내<summary>더보기</summary>"
                                       "<summary>환불 불가</summary></details>좌석 선택").stdout)
        body = "환불 불가 좌석 선택 <h2>신청 절차</h2>좌석 선택 환불 불가"
        self.assertEqual(check(body).returncode, 0)
        self.assertIn("ORDER", check(body, "--from-text", "신청 절차").stdout)
        self.assertEqual(check(body, "--from-text", "없는 제목").returncode, 2)

        # A matching phrase in the introduction must not conceal an early
        # caption when reading from a heading, including a repeated heading.
        repeated = ("신청 안내 환불 불가 좌석 선택"
                    "<h2>1. 신청 <b>안내</b></h2>환불 불가 좌석 선택"
                    "<h2 hidden>신청 안내</h2><h2>2. 신청 안내</h2>"
                    "<figure><figcaption>자리 고르기</figcaption></figure>"
                    "환불 불가 좌석 선택")
        early = check(repeated, "--entry", "신청 안내", "--alias", "자리 고르기")
        self.assertEqual(early.returncode, 1, early.stderr)
        self.assertEqual(early.stdout.count("ORDER"), 1)
        self.assertEqual(early.stdout.count("OK"), 2)
        self.assertIn("자리고르기", early.stdout)
        self.assertEqual(check(repeated, "--entry", "신청 안내").returncode, 0)
        self.assertEqual(check(repeated, "--entry", "좌석 선택").returncode, 2)
        self.assertEqual(check(repeated, "--entry", "신청 안내",
                               "--from-text", "안내").returncode, 2)
        self.assertEqual(check(repeated, "--alias", "대기",
                               "--before", "조건", "입장").returncode, 2)

    def test_article_literals_keep_separators_and_spaces(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "readme.html"

            def inspect(body, *args):
                page.write_text(body, encoding="utf-8")
                return subprocess.run([sys.executable, "-B", "-X", "utf8",
                                       str(SCRIPTS / "check-order.py"), str(page),
                                       "--literal", r"team\Open Day", *args],
                                      capture_output=True, encoding="utf8")

            correct = r"<p>team&#92;<b>Open Day</b></p>"
            self.assertEqual(inspect(correct).returncode, 0)
            self.assertEqual(inspect(correct + "비용 신청", "--before", "비용", "신청").returncode, 0)
            for body in ["teamOpen Day", r"team\OpenDay", r"team\<br>Open Day",
                         r"<p>team\</p>Open Day", r"<details>team\Open Day</details>",
                         r'<img alt="team\Open Day">', r"team\open day"]:
                result = inspect(body)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("MISSING", result.stdout)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_same_cases_at_different_focus_targets(self):
        script = """
const {checkCases} = require(process.argv[1]);
const assert = require('node:assert/strict');
const plan = {}, actual = {};
for (const primary of ['inspect', 'wait', 'restore']) {
  for (const focus of ['default', 'search', 'text']) {
    const expectedEnter = focus === 'default' ? (primary === 'restore' ? null : primary)
                                             : (focus === 'text' ? 'newline' : 'search');
    const name = primary + '/' + focus;
    plan[name] = {expected:primary, expectedEnter, blocked:['write']};
    actual[name] = {title:primary, enabled:[primary,'search','newline'], primary,
                    enter:expectedEnter, advised:[], message:'확인', rows:['1건']};
  }
}
const check = () => checkCases(plan, actual, {write:/저장하세요/});
assert.deepEqual(check(), []);
for (const [name, state] of Object.entries(actual)) {
  const original = state.enter;
  state.enter = original === null ? state.primary : null;
  assert.deepEqual(check().map(h=>[h.name,h.rule]), [[name,'enter']]);
  state.enter = original;
}
"""
        subprocess.run(["node", "-e", script, str(SCRIPTS / "check-copy.cjs")], check=True)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_default_key_has_its_own_expectation(self):
        script = """
const {checkStates, checkCases} = require(process.argv[1]);
const assert = require('node:assert/strict');
const state = {title:'검토', enabled:['read','close'], primary:'read', enter:'close',
               advised:['read'], message:'확인', rows:['1건']};
const plan = {expected:'read', expectedEnter:'close', blocked:['write']};
for (const check of [
  (p,s)=>checkStates([{...s,...p}]),
  (p,s)=>checkCases({x:p},{x:s},{write:/저장하세요/})
]) {
  assert.deepEqual(check(plan,state), []);
  assert.deepEqual(check({...plan,expectedEnter:null},{...state,enter:null}), []);
  assert.deepEqual(check(plan,{...state,enter:'read'}).map(h=>h.rule), ['enter']);
  assert.deepEqual(check(plan,{...state,primary:'close'}).map(h=>h.rule), ['primary']);
  assert.deepEqual(check(plan,{...state,enabled:['read']}).map(h=>h.rule), ['unavailable']);
  for (const expectedEnter of ['',false,0]) {
    assert.throws(()=>check({...plan,expectedEnter},state),TypeError);
  }
  assert.throws(()=>check({...plan,explicit:true,expectedEnter:'read'},
                          {...state,enter:'read'}),TypeError);
  assert.deepEqual(check({...plan,explicit:true,expectedEnter:null},state).map(h=>h.rule), ['enter']);
}
const forged = {...state,expectedEnter:'close'};
assert.deepEqual(checkCases({x:{expected:'read',blocked:[]}},{x:forged},
                             {write:/저장하세요/}).map(h=>h.rule), ['enter']);
"""
        subprocess.run(["node", "-e", script, str(SCRIPTS / "check-copy.cjs")], check=True)

    @unittest.skipUnless(shutil.which("node"), "requires Node.js")
    def test_actions_in_displayed_states(self):
        script = """
const assert = require("node:assert/strict");
const {checkStates} = require(process.argv[1]);
const hold = {title:"예약 보류", enabled:["inspect","reload"], primary:"inspect",
  expected:"inspect", enter:"inspect", advised:["inspect"]};
const restore = {title:"복원 대기", enabled:["replace"], primary:"replace",
  expected:"replace", enter:null, advised:["replace"], explicit:true};
assert.deepEqual(checkStates([hold, restore]), []);
assert.deepEqual(checkStates([hold, {...hold, title:" 예약  보류 ", enter:"reload",
  advised:["replace"], primary:"reload"}]).map(x=>x.rule),
  ["same-title","primary","enter","unavailable"]);
assert.deepEqual(checkStates([{...restore,enter:"replace"}]).map(x=>x.rule),["enter"]);
assert.deepEqual(checkStates([{...hold,expected:null,enter:null,primary:null,
  enabled:[], advised:[]}]), []);
assert.throws(()=>checkStates([]), TypeError);
assert.throws(()=>checkStates([{...hold,advised:null}]), TypeError);
const rules = {replace:/다시 신청하세요|apply again/i};
const detail = {...hold, visible:["승인 보류", "먼저 다시   신청하세요.", "Apply again."]};
assert.deepEqual(checkStates([detail],rules).map(h=>[h.rule,h.command,h.line]),
  [["unavailable-in-text","replace",1],["unavailable-in-text","replace",2]]);
assert.deepEqual(checkStates([{...restore,visible:detail.visible}],rules),[]);
assert.deepEqual(checkStates([{...hold,visible:["다시 신청할 수 없습니다."]}],rules),[]);
assert.throws(()=>checkStates([hold],rules), TypeError);
assert.throws(()=>checkStates([detail]), TypeError);
assert.throws(()=>checkStates([detail],{replace:/apply/g}), TypeError);
"""
        subprocess.run(["node", "-e", script, str(SCRIPTS / "check-copy.cjs")], check=True)

    def test_unlisted_warning_and_independent_update_order(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "notice.html"
            def check(body, *args):
                page.write_text("<h2>첫 구매</h2>자동 갱신 해제 후 변경 확정"
                                "<h2>구독 변경</h2>" + body, encoding="utf8")
                return subprocess.run([sys.executable, "-B", "-X", "utf8",
                                       str(SCRIPTS / "check-order.py"), str(page), "--scan", *args],
                                      capture_output=True, encoding="utf8")

            act = "<ol><li>월간 선택</li><li>변경 <b>확정</b></li></ol>"
            note = "<p>자동 갱신 해제. 다시 선택하지 마세요.</p>"
            args = ["--entry", "구독 변경", "--before", "자동 갱신 해제", "변경 확정"]
            late = check(act + note, *args)
            self.assertEqual(late.returncode, 1)
            self.assertIn("REVIEW", late.stdout)
            self.assertIn("ORDER", late.stdout)
            self.assertIn("OK", late.stdout)
            self.assertEqual(check(note + act, *args).returncode, 0)
            scan = check(act + "<p>Do <b>not</b> enroll again</p><div hidden>금지</div>")
            self.assertEqual(scan.returncode, 0)
            self.assertIn("enroll again", scan.stdout)
            self.assertNotIn("금지", scan.stdout)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_required_states_and_lower_labels(self):
        script = """
const {checkCases} = require(process.argv[1]);
const assert = require('node:assert/strict');
const plan = {offline:{expected:'read',blocked:['send']},
              retry:{expected:'send',blocked:[],explicit:true,minRows:0}};
const status = {title:'검증 실패',message:'기록 확인',rows:['응답 없음'],
                primary:'read',enter:'read',enabled:['read'],advised:['read']};
const retry = {...status, title:'재시도',message:'직접 보내세요',rows:[],
               enabled:['send'],primary:'send',enter:null,advised:['send']};
const rules = {send:/보내세요|send again/i};
const check = overrides => checkCases(plan,{offline:{...status,...overrides},retry},rules);
assert.deepEqual(check({}),[]);
assert.equal(checkCases(plan,{retry},rules)[0].rule,'missing-case');
assert.equal(check({rows:['  ' ]})[0].rule,'missing-output');
assert.equal(check({rows:['오류','지금 보내세요']})[0].rule,'unavailable-in-text');
assert.equal(check({enabled:['read','send']})[0].rule,'enabled-while-blocked');
assert.deepEqual(check({primary:null,enter:null,expected:null}).map(h=>h.rule),['primary','enter']);
assert.throws(()=>checkCases(plan,{offline:status,retry},{read:/읽기/}), TypeError);
"""
        tool = str(SCRIPTS / "check-copy.cjs")
        subprocess.run(["node", "-e", script, tool], check=True)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "widget.js"
            source.write_text("draw(title)\ndraw(row.fileIssue ?? task.lastError)\n", encoding="utf8")
            trace = subprocess.check_output(["node", tool, "--scan", str(source)], encoding="utf8")
            self.assertIn("2 draw(row.fileIssue", trace)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_feedback_requires_the_correction_in_the_changed_message(self):
        script = """
const {checkFeedback} = require(process.argv[1]);
const assert = require('node:assert/strict');
const required = {past:[/출발일/, /오늘부터|오늘 이후/]};
const check = text => checkFeedback(required, {past:text, help:'출발일은 오늘부터'});
assert.deepEqual(check('출발일은 오늘 이후로 선택하세요.'), []);
assert.deepEqual(check('입력을 확인하세요.').map(v=>v.index), [0,1]);
assert.deepEqual(check('출발일 확인'), [{name:'past',rule:'missing-feedback',index:1}]);
assert.deepEqual(check('오늘부터 선택하세요.'), [{name:'past',rule:'missing-feedback',index:0}]);
const before = {past:[/예약 가능/]};
assert.equal(checkFeedback(required,{past:'출발일 오늘부터, 예약 가능'},before)[0].rule,'stale-feedback');
const after = {valid:[/출발일 오류/]};
assert.deepEqual(checkFeedback({valid:[]},{valid:''},after),[]);
assert.equal(checkFeedback({valid:[]},{valid:'출발일 오류'},after)[0].rule,'stale-feedback');
assert.throws(()=>checkFeedback(required,{},after), TypeError);
assert.throws(()=>checkFeedback(required,{},{past:[/위험/y]}), TypeError);
assert.equal(checkFeedback(required, {})[0].rule,'missing-case');
assert.throws(()=>checkFeedback({past:[]}, {}), TypeError);
assert.throws(()=>checkFeedback({past:[/.*/]}, {}), TypeError);
assert.throws(()=>checkFeedback({past:[/날짜/g]}, {}), TypeError);
assert.throws(()=>check(null), TypeError);
"""
        subprocess.run(["node", "-e", script, str(SCRIPTS / "check-copy.cjs")], check=True)

    def contrast(self, *colors):
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "contrast.py"),
                               *colors], capture_output=True, encoding="utf8")

    def test_contrast_pairs(self):
        result = self.contrast("#FFFFFF", "000000", "#767676")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("text/background 21.000:1", result.stdout)
        self.assertIn("accent/background 4.542:1", result.stdout)
        self.assertIn("accent/text", result.stdout)
        mid = self.contrast("777777", "ffffff").stdout
        self.assertIn("4.5: False", mid)
        self.assertIn(">= 3: True", mid)
        self.assertIn(">= 3: False", self.contrast("aaaaaa", "ffffff").stdout)

    def test_ambiguous_background_is_not_measured(self):
        for color in ("transparent", "abcd", "#1234567", "4f4f4f00", "red", " #000000"):
            with self.subTest(color=color):
                result = self.contrast("FFFFFF", "000000", color)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_composed_ui_copy(self):
        script = """
const {checkCopy} = require(process.argv[1]);
const assert = require("node:assert/strict");
const input = Object.freeze(["설정 파일 파일 3개", "비활성 모드의 파일 · 파일 11개",
  "보관 문서·문서 3건", "1팀 팀 남음", "끄기 · 끄기", "화면 복원 · 화면 복원",
  "파일 3개", "설정 파일 3개", "연필·연필깎이", "1팀 남음 · 7팀 신청",
  "파일", "파일 11개", "개인 설정 · 개인 정보", "이동 · 10번 → 3번"]);
const hits = checkCopy(input);
assert.deepEqual(hits.map(x => x.rule), ["unit", "unit", "unit", "unit", "action", "phrase"]);
assert.deepEqual(hits.map(x => x.index), [0, 1, 2, 3, 4, 5]);
assert.deepEqual(hits.map(x => x.label), input.slice(0, 6));
assert.deepEqual(checkCopy(["비활성 모드 · 모드 3개", "보관 문서ㆍ문서 3건", "패치 패치 2개",
  "3번 번 이동", "보관 문서 3건", "3번 · 번호 변경"]).map(x => x.index), [0, 1, 2, 3]);
assert.throws(() => checkCopy("단일 문구"), TypeError);
assert.throws(() => checkCopy([null]), TypeError);
"""
        subprocess.run(["node", "-e", script, str(SCRIPTS / "check-copy.cjs")], check=True)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_audit_rejects_remote_page_before_loading_axe(self):
        script = """
const audit = require(process.argv[1]);
(async () => {
  const results = [];
  for (const url of ["https://example.com/", "http://localhost.example/", "file://server/doc"]) {
    try { await audit({url: () => url}); }
    catch (err) { results.push(err.message); }
  }
  console.log(JSON.stringify(results));
})();
"""
        output = subprocess.check_output(["node", "-e", script, str(SCRIPTS / "audit.cjs")],
                                         encoding="utf8")
        self.assertEqual(json.loads(output), ["Use a local test fixture."] * 3)

    @unittest.skipUnless(shutil.which("node"), "Node unavailable")
    def test_paste_layout_rejects_silent_visual_loss(self):
        script = """
const { checkPaste } = require(process.argv[1]);
const { rejects } = require("node:assert/strict");
const boxes = {
  title: [0, 12, 240], a: [0, 80, 50], b: [70, 80, 50],
  x: [50, 130, 100], y: [50, 155, 25]
};
const page = {
  url: () => "about:blank", evaluate: () => ({ width: 390, height: 600 }),
  locator: key => ({
    isVisible: () => Boolean(boxes[key]),
    boundingBox: () => {
      const [x, y, width] = boxes[key];
      return { x, y, width, height: 18 };
    }
  })
};
const check = () => checkPaste(page, {
  cover: "title", rows: [["a", "b"]], bars: [["x", 4], ["y", 1]]
});
(async () => {
  await check();
  for (const [key, defect, error] of [
    ["title", null, /hidden/], ["title", [0, 610, 240], /first screen/],
    ["title", [-240, 12, 240], /first screen/], ["title", [390, 12, 240], /first screen/],
    ["b", [0, 105, 50], /horizontal row/], ["y", [50, 155, 100], /ratio/],
    ["x", [55, 130, 100], /origin/]
  ]) {
    const original = boxes[key];
    boxes[key] = defect;
    await rejects(check, error);
    boxes[key] = original;
  }
  page.url = () => "https://example.com/";
  await rejects(check, /local test fixture/);
})().catch(err => { console.error(err); process.exitCode = 1; });
"""
        subprocess.run(["node", "-e", script, str(SCRIPTS / "audit.cjs")], check=True)
