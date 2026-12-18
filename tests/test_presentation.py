"""Read-only briefing selection, rendering, limits, and HTTP behavior."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.request

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/planning-with-files/scripts/presentation.py'
spec = importlib.util.spec_from_file_location('presentation', SCRIPT)
presentation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(presentation)

PLAN = '''# Task Plan: Sample

## Goal
Understand the system.

## Next Step
Check evidence.

## Current Phase
Phase 1

### Phase 1: Research
- [ ] Check evidence
- **Status:** complete

### Phase 2: Delivery
- **Status:** pending
'''


@pytest.fixture(autouse=True)
def clear_selectors(monkeypatch):
    monkeypatch.delenv('PLAN_ID', raising=False)
    monkeypatch.delenv('PWF_PLAN_ROOT', raising=False)


def named(root, name='alpha'):
    directory = root / '.planning' / name
    directory.mkdir(parents=True)
    (directory / 'task_plan.md').write_text(PLAN)
    return directory


def test_selection_and_fail_closed(tmp_path, monkeypatch):
    (tmp_path / 'task_plan.md').write_text('root decoy')
    first = named(tmp_path)
    assert presentation.resolve(tmp_path) == first
    named(tmp_path, 'beta')
    with pytest.raises(ValueError, match='Multiple plans'):
        presentation.resolve(tmp_path)
    monkeypatch.setenv('PLAN_ID', 'alpha')
    assert presentation.resolve(tmp_path) == first
    monkeypatch.setenv('PLAN_ID', 'missing')
    with pytest.raises(ValueError, match='did not resolve'):
        presentation.resolve(tmp_path)
    monkeypatch.setenv('PWF_PLAN_ROOT', 'relative')
    with pytest.raises(ValueError, match='absolute'):
        presentation.resolve(tmp_path)


def test_phase_interpretation_is_conservative():
    text = PLAN + '''\n### Phase 3: Ambiguous
- **Status:** pending
- **Status:** complete

```
### Phase 4: Example
- **Status:** complete
```
<!-- ### Phase 5: Hidden -->
'''
    result = presentation.extract_plan(text)
    assert result['goal'] == 'Understand the system.'
    assert [p['status'] for p in result['phases']] == ['in_progress', 'pending', 'unknown']
    assert result['phases'][0]['recorded_status'] == 'complete'


def test_scope_links_limits_and_snapshot_escaping(tmp_path):
    plan = named(tmp_path)
    (plan / 'findings.md').write_text('</script><script>alert(1)</script>')
    (plan / 'extra.md').write_text('Extra')
    (plan / 'large.md').write_bytes(b'x' * (presentation.MAX_FILE + 1))
    (tmp_path / 'secret.md').write_text('outside')
    (plan / 'link.md').symlink_to(tmp_path / 'secret.md')
    data = presentation.collect(plan, tmp_path)
    docs = {d['name']: d for d in data['documents']}
    assert docs['link.md']['state'].startswith('excluded')
    assert docs['large.md']['state'].startswith('excluded')
    assert docs['extra.md']['text'] == 'Extra'
    assert 'secret.md' not in docs
    output = presentation.page(data).decode()
    assert '</script><script>alert(1)</script>' not in output
    assert '\\u003c/script\\u003e' in output
    assert 'outside' not in json.dumps(data)


def test_legacy_only_includes_core(tmp_path):
    (tmp_path / 'task_plan.md').write_text(PLAN)
    (tmp_path / 'private.md').write_text('private')
    data = presentation.collect(tmp_path, tmp_path)
    assert [d['name'] for d in data['documents']] == list(presentation.CORE)
    assert any('Legacy' in w for w in data['warnings'])


def test_arena_preview_host_binding_and_frame_policy(tmp_path):
    """Arena's preview proxy needs a non-loopback bind and iframe allowance."""
    (tmp_path / 'task_plan.md').write_text(PLAN)
    env = os.environ.copy()
    env.pop('PLAN_ID', None)
    env.pop('PWF_PLAN_ROOT', None)
    proc = subprocess.Popen(
        [sys.executable, str(SCRIPT), '--project', str(tmp_path), '--host', '0.0.0.0',
         '--port', '0', '--access-key'],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    try:
        line = proc.stdout.readline().strip()
        assert 'listening on 0.0.0.0:' in line
        port = int(line.rsplit(':', 1)[1])
        token = proc.stdout.readline().strip().split(': ', 1)[1]
        url = f'http://127.0.0.1:{port}/'
        request = urllib.request.Request(
            url, headers={'Host': f'{port}-arena-preview.e2b.app', 'Origin': 'https://arena.ai'})
        with urllib.request.urlopen(request) as response:
            policy = response.headers['Content-Security-Policy']
            assert 'frame-ancestors \'self\' https://arena.ai https://*.arena.ai' in policy
            assert response.headers['X-Content-Type-Options'] == 'nosniff'
        report = urllib.request.Request(
            f'http://127.0.0.1:{port}/api/report',
            headers={'Host': f'{port}-arena-preview.e2b.app', 'X-Planman-Key': token})
        with urllib.request.urlopen(report) as response:
            assert json.load(response)['plan']['title'] == 'Sample'
    finally:
        proc.terminate()
        proc.wait(timeout=5)
        proc.stdout.close()
        proc.stderr.close()


def test_http_refresh_auth_and_export(tmp_path):
    (tmp_path / 'task_plan.md').write_text(PLAN)
    env = os.environ.copy()
    env.pop('PLAN_ID', None)
    env.pop('PWF_PLAN_ROOT', None)
    proc = subprocess.Popen([sys.executable, str(SCRIPT), '--project', str(tmp_path), '--port', '0', '--access-key'],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    try:
        line = proc.stdout.readline().strip()
        port = int(line.rsplit(':', 1)[1])
        token = proc.stdout.readline().strip().split(': ', 1)[1]
        url = f'http://127.0.0.1:{port}'
        with urllib.request.urlopen(url + '/') as response:
            assert b'Open your workspace' in response.read()
            assert "default-src 'none'" in response.headers['Content-Security-Policy']
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(url + '/api/report')
        assert e.value.code == 401
        def fetch(path):
            return urllib.request.urlopen(urllib.request.Request(url + path, headers={'X-Planman-Key': token})).read()
        assert json.loads(fetch('/api/report'))['plan']['next'] == 'Check evidence.'
        (tmp_path / 'task_plan.md').write_text(PLAN.replace('Check evidence.', 'Review results.'))
        assert json.loads(fetch('/api/report'))['plan']['next'] == 'Review results.'
        assert b'Review results.' in fetch('/snapshot')
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(url + '/markdown.zip')
        assert e.value.code == 401
        with pytest.raises(urllib.error.HTTPError) as e:
            fetch('/markdown.zip')
        assert e.value.code == 409 and b'progress.md: missing' in e.value.read()
        import io, zipfile
        originals = {'task_plan.md': b'\xef\xbb\xbfPlan\r\n', 'progress.md': b'Progress\r\n', 'findings.md': b'Findings\n'}
        for name, contents in originals.items():
            (tmp_path / name).write_bytes(contents)
        with zipfile.ZipFile(io.BytesIO(fetch('/markdown.zip'))) as archive:
            assert set(archive.namelist()) == set(originals)
            assert {name: archive.read(name) for name in originals} == originals
        (tmp_path / 'findings.md').unlink()
        (tmp_path / 'findings.md').symlink_to(tmp_path / 'progress.md')
        with pytest.raises(urllib.error.HTTPError) as e:
            fetch('/markdown.zip')
        assert e.value.code == 409 and b'symbolic link' in e.value.read()
        assert not (tmp_path / 'planman-briefing.html').exists()
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(urllib.request.Request(url + '/api/report', data=b'x', method='POST'))
        assert e.value.code == 501
    finally:
        proc.terminate()
        proc.wait(timeout=5)
        proc.stdout.close()
        proc.stderr.close()


def test_explicit_artifacts_are_contained(tmp_path):
    plan = named(tmp_path)
    (tmp_path / 'docs').mkdir()
    (tmp_path / 'docs' / 'notes.md').write_text('selected notes')
    (tmp_path / 'docs' / 'link.md').symlink_to(tmp_path / 'docs' / 'notes.md')
    paths = presentation.validate_artifacts(['docs/notes.md', 'docs/link.md'])
    docs = presentation.collect(plan, tmp_path, paths)['documents']
    assert next(d for d in docs if d['name'] == 'project/docs/notes.md')['text'] == 'selected notes'
    assert next(d for d in docs if d['name'] == 'project/docs/link.md')['state'].startswith('excluded')
    for path in ('../secret.md', '/etc/secret.md', '.git/config.md', 'docs/file.txt'):
        with pytest.raises(ValueError):
            presentation.validate_artifacts([path])


def test_replaced_plan_directory_is_not_followed(tmp_path):
    plan = named(tmp_path)
    other = tmp_path / 'other'
    other.mkdir()
    (other / 'task_plan.md').write_text('private')
    plan.rename(plan.with_name('old'))
    plan.symlink_to(other, target_is_directory=True)
    with pytest.raises(OSError):
        presentation.collect(plan, tmp_path)


def test_progress_timeline_preserves_recorded_order_and_ignores_examples():
    text = '''# Progress
## Session: 2026-01-02
### Phase 1: Explore
- **Status:** complete
- Actions taken:
  - Read source
```
### Phase 9: Example
- Not real
```
<!-- ### Phase 8: Hidden -->
### Phase 2: Verify
- Run checks
## Session: Date not known
### Phase 1: Revisit
- Recheck results
## Test Results
- This is not a session entry
'''
    result = presentation.progress_timeline(text)
    assert result['mode'] == 'timeline'
    assert [g['phase'] for g in result['groups']] == ['Phase 1: Explore', 'Phase 2: Verify', 'Phase 1: Revisit']
    assert [g['session'] for g in result['groups']] == ['Session: 2026-01-02', 'Session: 2026-01-02', 'Session: Date not known']
    assert 'Read source' in result['groups'][0]['entries']
    assert not result['omitted']
    assert presentation.progress_timeline('## Test Results\n- pass')['groups'] == []


def test_progress_timeline_reports_truncation():
    text = '## Session: example\n### Phase 1: Work\n' + ''.join(f'- item {i}\n' for i in range(12))
    group = presentation.progress_timeline(text)['groups'][0]
    assert len(group['entries']) == 8 and group['truncated']
    long_text = '## Session: example\n' + ''.join(f'### Phase {i}: Work\n' for i in range(101))
    result = presentation.progress_timeline(long_text)
    assert len(result['groups']) == 100 and result['omitted']


def test_snapshot_contains_timeline_and_theme_controls(tmp_path):
    (tmp_path / 'task_plan.md').write_text(PLAN)
    (tmp_path / 'progress.md').write_text('## Session: Yesterday\n### Phase 1: Work\n- Done\n')
    data = presentation.collect(tmp_path, tmp_path)
    assert data['timeline']['groups'][0]['entries'] == ['Done']
    output = presentation.page(data).decode()
    assert 'Progress timeline' in output
    assert 'id="theme"' in output
    assert "themeChoice || 'dark'" in output
    assert '<html lang="en" data-theme="dark">' in output


def test_cross_reference_index_targets_core_documents_only(tmp_path):
    (tmp_path / 'task_plan.md').write_text('# Plan\n### Phase 1: Discovery\n')
    (tmp_path / 'progress.md').write_text('## Session: First\n### Phase 2: Verification\n')
    (tmp_path / 'findings.md').write_text('## Research Findings\n- See Phase 1: Discovery.\n')
    data = presentation.collect(tmp_path, tmp_path)
    progress_refs = {r['label']: r for r in data['references']['progress.md']}
    findings_refs = {r['label']: r for r in data['references']['findings.md']}
    assert progress_refs['Phase 1: Discovery']['anchor'] == 'pwf-plan-line-1'
    assert progress_refs['findings.md']['anchor'] == 'pwf-findings-top'
    assert findings_refs['Phase 2: Verification']['anchor'] == 'pwf-progress-line-1'
    assert findings_refs['progress.md']['view'] == 'Progress'
    assert 'progress.md' not in progress_refs


def test_cross_reference_ambiguity_and_fenced_content(tmp_path):
    (tmp_path / 'task_plan.md').write_text('''# Plan
### Phase 1: Discovery
```
### Phase 9: Fictional
```
<!--
### Phase 8: Hidden
-->
''')
    (tmp_path / 'progress.md').write_text('## Session: A\n### Phase 1: Discovery\n')
    (tmp_path / 'findings.md').write_text('## Research Findings\n')
    refs = presentation.collect(tmp_path, tmp_path)['references']['findings.md']
    labels = {r['label'] for r in refs}
    assert 'Phase 1' not in labels and 'Phase 1: Discovery' not in labels
    assert 'Phase 9' not in labels and 'Phase 8' not in labels


def test_agent_suggested_links_validate_both_ends(tmp_path):
    plan = '# Plan\n## Approach\nA design.\n'
    progress = '# Progress\n- We chose this direction after review.\n'
    findings = '# Findings\n## Evaluation\nEvidence here.\n'
    for name, text in [('task_plan.md', plan), ('progress.md', progress), ('findings.md', findings)]:
        (tmp_path / name).write_text(text)
    link = {'source_file': 'progress.md', 'source_line': 2,
            'source_line_text': '- We chose this direction after review.', 'text': 'this direction',
            'target_file': 'task_plan.md', 'target_line': 2, 'target_heading': '## Approach'}
    map_file = tmp_path / 'presentation-links.json'
    map_file.write_text(json.dumps({'version': 1, 'links': [link]}))
    data = presentation.collect(tmp_path, tmp_path)
    ref = data['agent_references']['progress.md']['1'][0]
    assert ref == {'label': 'this direction', 'view': 'Plan', 'anchor': 'pwf-plan-line-1', 'kind': 'agent'}
    assert (tmp_path / 'progress.md').read_text() == progress
    (tmp_path / 'task_plan.md').write_text(plan.replace('## Approach', '## Changed'))
    data = presentation.collect(tmp_path, tmp_path)
    assert data['agent_references'] == {}
    assert any('stale' in w for w in data['warnings'])


def test_agent_map_rejects_untrusted_targets_and_code(tmp_path):
    (tmp_path / 'task_plan.md').write_text('# Plan\n```\n## Hidden\n```\n## Real\n')
    (tmp_path / 'progress.md').write_text('# Progress\n- `look here`\n- go to https://example.test/look-here\n')
    base = {'source_file': 'progress.md', 'source_line': 2, 'source_line_text': '- `look here`',
            'text': 'look here', 'target_file': 'task_plan.md', 'target_line': 5, 'target_heading': '## Real'}
    hidden = dict(base, target_line=3, target_heading='## Hidden')
    (tmp_path / 'presentation-links.json').write_text(json.dumps({'version': 1, 'links': [base, hidden]}))
    result = presentation.collect(tmp_path, tmp_path)
    assert not result['agent_references']
    assert any('2 suggested' in w for w in result['warnings'])


def test_http_without_access_key_is_default(tmp_path):
    (tmp_path / 'task_plan.md').write_text(PLAN)
    env = os.environ.copy()
    env.pop('PLAN_ID', None)
    env.pop('PWF_PLAN_ROOT', None)
    proc = subprocess.Popen([sys.executable, str(SCRIPT), '--project', str(tmp_path), '--port', '0'],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    try:
        port = int(proc.stdout.readline().strip().rsplit(':', 1)[1])
        assert 'Access key OFF' in proc.stdout.readline()
        url = f'http://127.0.0.1:{port}'
        with urllib.request.urlopen(url + '/api/report') as response:
            assert json.loads(response.read())['plan']['goal'] == 'Understand the system.'
        with urllib.request.urlopen(url + '/') as response:
            assert b'const REQUIRE_KEY = false;' in response.read()
    finally:
        proc.terminate()
        proc.wait(timeout=5)
        proc.stdout.close()
        proc.stderr.close()


def test_alternate_session_timeline_uses_only_actions_and_source_lines():
    fixture = Path(__file__).parent / 'fixtures/presentation-alt/progress.md'
    lines = fixture.read_text().splitlines()
    result = presentation.progress_timeline(fixture.read_text())
    groups = result['groups']
    assert result['mode'] == 'actions'
    assert len(groups) == 3
    assert [g['phase'] for g in groups] == ['Recorded action'] * 3
    assert groups[0]['entries'] == ['Reviewed the existing design.']
    assert groups[1]['entries'] == ['Ran an initial check; it failed and needs investigation.', 'Retained the failure for review.']
    assert groups[2]['entries'] == ['Drafted a follow-up.']
    for group in groups:
        assert group['entries'][0] in lines[group['source_line']]
    assert not any('Last result' in item for g in groups for item in g['entries'])
    assert not result['omitted']


def test_alternate_session_empty_and_truncated():
    assert not presentation.progress_timeline('## Planning session\n### Current Status\n- Not an action\n')['groups']
    text = '## Planning session\n### Actions Taken\n- ' + 'x' * 301 + '\n'
    group = presentation.progress_timeline(text)['groups'][0]
    assert len(group['entries'][0]) == 300 and group['truncated']
    text = '## Planning session\n### Actions Taken\n' + ''.join(f'- Action {i}\n' for i in range(101))
    result = presentation.progress_timeline(text)
    assert len(result['groups']) == 100 and result['omitted']
    assert result['mode'] == 'actions'


def test_action_log_renders_a_small_recent_window_and_full_source_order():
    assert "timeline&&timeline.mode==='actions')return renderActionLog(timeline)" in presentation.PAGE
    import shutil
    if not shutil.which('node'):
        pytest.skip('Node.js is needed to exercise the browser-side activity log')
    code = presentation.PAGE.split('function actionExcerpt(', 1)[1].split('\nfunction renderTimeline(', 1)[0]
    script = r'''
class Element {
  constructor(tag) { this.tag=tag; this.children=[]; this.text=''; this.className=''; }
  append(...items) { this.children.push(...items); }
  get textContent() { return this.text + this.children.map(x=>x.textContent||'').join(''); }
  set textContent(value) { this.text=String(value); this.children=[]; }
  focus() {} scrollIntoView() {}
}
function node(tag,text,cls) { const e=new Element(tag); if(text!==undefined)e.textContent=text; if(cls)e.className=cls; return e; }
function card(title) { const e=node('section',undefined,'card');e.append(node('h2',title));return e; }
function inline(el,text) { el.textContent=text; }
function openJournal() {}
function summaryItem() { return node('div','Agent summary'); }
let lastData={agent_summaries:{items:[{state:'current',placement:'timeline',category:'observation',timeline_line:7}]}};
function $() { return null; }
''' + 'function actionExcerpt(' + code + r'''
const groups=Array.from({length:7},(_,i)=>({session:'Planning session',phase:'Recorded action',entries:['Action '+(i+1)+' details'],source_line:i,truncated:false}));
const section=renderActionLog({groups,omitted:false}),recent=section.children.find(x=>x.className.includes('activity-recent'));
const all=section.children.find(x=>x.tag==='details'),full=all.children[1];
console.log(JSON.stringify({recent:recent.children.map(x=>x.textContent),full:full.children.map(x=>x.textContent),latestId:recent.children[0].id,button:recent.children[0].children.slice(-1)[0].textContent}));
'''
    result = subprocess.run(['node', '-e', script], capture_output=True, text=True, check=True)
    value = json.loads(result.stdout)
    assert len(value['recent']) == 5
    assert 'Action 7 of 7' in value['recent'][0] and 'Action 3 of 7' in value['recent'][-1]
    assert 'Agent summary' in value['recent'][0]
    assert [f'Action {i} of 7' in item for i, item in enumerate(value['full'], 1)] == [True] * 7
    assert value['latestId'] == 'latest-action'
    assert value['button'] == 'Open full journal entry'


def test_findings_overview_reads_bullets_paragraphs_and_table_rows_safely():
    import shutil
    if not shutil.which('node'):
        pytest.skip('Node.js is needed to exercise the browser-side Findings parser')
    code = presentation.PAGE.split('function compactPreview(', 1)[1].split('\nfunction compactText(', 1)[0]
    text = '''# Findings
## Existing work and evidence
- A recorded bullet.

## Phase 2 reference decision
The decision paragraph has one line,
and continues on the next.

## Technical Decisions
| Decision | Rationale |
| --- | --- |
| Keep the source | It is independently checked. |

## Fenced example
```md
## Not a real section
- Not an excerpt.
```
<!--
## Commented example
- Not an excerpt either.
-->
'''
    script = 'function compactPreview(' + code + r'''
const text=JSON.parse(process.argv[1]),result=findingsOverview({state:'readable',text});
console.log(JSON.stringify({selected:result.sections[result.selected].title,sections:result.sections.map(s=>({title:s.title,items:s.items}))}));
'''
    result = subprocess.run(['node', '-e', script, json.dumps(text)], capture_output=True, text=True, check=True)
    value = json.loads(result.stdout)
    sections = {section['title']: section['items'] for section in value['sections']}
    assert value['selected'] == 'Existing work and evidence'
    assert sections['Existing work and evidence'][0]['type'] == 'bullet'
    assert sections['Phase 2 reference decision'][0]['type'] == 'paragraph'
    assert sections['Phase 2 reference decision'][0]['text'] == 'The decision paragraph has one line, and continues on the next.'
    table = sections['Technical Decisions'][0]
    assert table['type'] == 'table'
    assert table['headers'] == ['Decision', 'Rationale']
    assert table['rows'][0]['cells'] == ['Keep the source', 'It is independently checked.']
    assert 'Not a real section' not in sections and 'Commented example' not in sections


def test_findings_picker_switches_sections_and_links_table_rows_to_source():
    import shutil
    if not shutil.which('node'):
        pytest.skip('Node.js is needed to exercise the Findings overview controls')
    parser = presentation.PAGE.split('function compactPreview(', 1)[1].split('\nfunction compactText(', 1)[0]
    renderer = presentation.PAGE.split('function openSourceLine(', 1)[1].split('\nfunction renderDocument(', 1)[0]
    text = '''# Findings
## Existing work and evidence
- A recorded bullet.

## Phase 2 reference decision
The decision is recorded in a paragraph.

## Technical Decisions
| Decision | Rationale |
| --- | --- |
| Keep the source | It is independently checked. |
'''
    script = 'function compactPreview(' + parser + '\nfunction openSourceLine(' + renderer + r'''
class Element {
  constructor(tag) { this.tag=tag;this.children=[];this.text='';this.className=''; }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children=items; }
  setAttribute(name,value) { this[name]=value; }
  get textContent() { return this.text+this.children.map(x=>x.textContent||'').join(''); }
  set textContent(value) { this.text=String(value);this.children=[]; }
}
function node(tag,text,cls){const e=new Element(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;}
function card(title){const e=node('section',undefined,'card');e.append(node('h2',title));return e;}
function inline(el,text){el.textContent=text;}
function showTab(){}
const d={state:'readable',text:JSON.parse(process.argv[1])},view=renderFindingsCard(d);
const picker=view.children.find(x=>x.tag==='select'),source=view.children.find(x=>x.className==='source'),items=view.children.find(x=>x.className==='findings-excerpts');
picker.value='1';picker.onchange();const paragraph=source.textContent;
picker.value='2';picker.onchange();const table=items.children[0],body=table.children[1],row=body.children.find(x=>x.className==='finding-table-row');
console.log(JSON.stringify({paragraph,tableSummary:table.children[0].textContent,tableRow:row.textContent,button:row.children[row.children.length-1].textContent}));
'''
    result = subprocess.run(['node', '-e', script, json.dumps(text)], capture_output=True, text=True, check=True)
    value = json.loads(result.stdout)
    assert value['paragraph'].startswith('From Phase 2 reference decision')
    assert 'Table · 1 row' in value['tableSummary']
    assert 'DecisionKeep the source' in value['tableRow']
    assert value['button'] == 'Open Findings · line 11'


def test_compact_preview_prefers_complete_sentence_and_reports_length():
    import shutil
    if not shutil.which('node'):
        pytest.skip('Node.js is needed to test compact text previews')
    code = presentation.PAGE.split('function compactPreview(', 1)[1].split('\nfunction findingsOverview(', 1)[0]
    script = 'function compactPreview(' + code + r'''
const text='This complete sentence has enough detail to stand alone and should never be clipped. More context follows in the full text.';
console.log(JSON.stringify(compactPreview(text,50)));
'''
    result = subprocess.run(['node', '-e', script], capture_output=True, text=True, check=True)
    value = json.loads(result.stdout)
    assert value['truncated'] and value['total'] > 50
    assert value['text'].startswith('This complete sentence')
    assert value['text'].endswith('clipped.…')
    assert value['shown'] == len('This complete sentence has enough detail to stand alone and should never be clipped.')


def test_phase_summary_counts_multiple_active_phases_without_a_percentage():
    import shutil
    if not shutil.which('node'):
        pytest.skip('Node.js is needed to exercise the phase status summary')
    code = presentation.PAGE.split('function phaseSummary(', 1)[1].split('\nfunction planHeadingLink(', 1)[0]
    script = 'function phaseSummary(' + code + r'''
function node(tag,text,cls){return {tag,text,cls,children:[],append(...x){this.children.push(...x)}}}
const phases=[{status:'complete'},{status:'in_progress'},{status:'in_progress'},{status:'pending'},{status:'unknown'}],value=phaseSummary(phases),blocked=phaseSummary(phases,'Phase 2 is blocked; Phase 3 resumed under narrower claims.');
console.log(JSON.stringify({summary:value.children[0].text,note:value.children[1].text,blockedNote:blocked.children[2].text}));
'''
    result = subprocess.run(['node', '-e', script], capture_output=True, text=True, check=True)
    value = json.loads(result.stdout)
    assert value['summary'] == 'Phase status · 1 complete · 2 in progress · 1 pending · 1 unknown'
    assert value['note'] == '2 phases are shown as in progress; no single active phase is inferred.'
    assert value['blockedNote'] == 'The current-work text contains blocker language; phase labels remain as written and do not mean all activity is unblocked.'


def test_synthetic_alternate_snapshot_data():
    fixture = Path(__file__).parent / 'fixtures/presentation-alt'
    data = presentation.collect(fixture, fixture)
    assert len(data['timeline']['groups']) == 3
    assert 'Existing work and evidence' in data['documents'][2]['text']
    assert b'findingsOverview' in presentation.page(data)


def test_overview_and_journal_dialog_are_part_of_snapshots(tmp_path):
    (tmp_path / 'task_plan.md').write_text(PLAN)
    (tmp_path / 'progress.md').write_text('## Planning session\n### Actions Taken\n- First.\n')
    output = presentation.page(presentation.collect(tmp_path, tmp_path)).decode()
    assert 'id="journal-dialog"' in output
    assert 'aria-labelledby="journal-title"' in output
    assert 'function compactText(' in output
    assert "button.onclick=()=>openJournal(g,button)" in output


def test_journal_entry_extracts_full_source_without_next_entry():
    import shutil
    if not shutil.which('node'):
        pytest.skip('Node.js is needed to exercise the browser-side extractor')
    code = presentation.PAGE.split('function journalEntry(', 1)[1].split('\nlet journalTrigger', 1)[0]
    script = "function journalEntry(" + code + "\nconst fs=require('fs');let x=JSON.parse(fs.readFileSync(0,'utf8'));console.log(JSON.stringify(journalEntry(x.text,x.start)));"
    text = '## Planning session\n### Actions Taken\n- First entry with a long detail.\n  - Nested point\n<!--\n- Not a real entry\n-->\n```\n- Example inside code\n```\n- Next entry\n'
    result = subprocess.run(['node', '-e', script], input=json.dumps({'text': text, 'start': 2}),
                            capture_output=True, text=True, check=True)
    entry = json.loads(result.stdout)
    assert 'First entry' in entry and 'Nested point' in entry and 'Example inside code' in entry
    assert '- Next entry' not in entry


def test_snapshot_includes_source_highlight_controls(tmp_path):
    (tmp_path / 'task_plan.md').write_text(PLAN)
    (tmp_path / 'progress.md').write_text('## Planning session\n### Actions Taken\n- An action.\n')
    html = presentation.page(presentation.collect(tmp_path, tmp_path)).decode()
    assert 'id="journal-show-source"' in html
    assert 'Show in Progress' in html
    assert 'source-highlight' in html
    assert 'Clear highlight' in html


def test_page_javascript_has_valid_syntax(tmp_path):
    import shutil
    if not shutil.which('node'):
        pytest.skip('Node.js is needed to check JavaScript syntax')
    script = presentation.PAGE.split('<script>', 1)[1].split('</script>', 1)[0]
    script = script.replace('__SNAPSHOT__', 'null').replace('__REQUIRE_KEY__', 'false')
    path = tmp_path / 'presentation.js'
    path.write_text(script, encoding='utf-8')
    subprocess.run(['node', '--check', str(path)], capture_output=True, text=True, check=True)


def test_task_lists_render_read_only_checkboxes_and_preserve_bullets():
    import shutil
    if not shutil.which('node'):
        pytest.skip('Node.js is needed to exercise the browser-side Markdown renderer')
    renderer = 'function markdown(' + presentation.PAGE.split('function markdown(', 1)[1].split('\nfunction card(', 1)[0]
    script = '''
class Element {
  constructor(tag) { this.tagName=tag; this.children=[]; this.classes=[]; this.classList={add: x=>this.classes.push(x)}; }
  append(...children) { this.children.push(...children); }
}
function node(tag,text,cls) { const e=new Element(tag); if(cls)e.classes.push(cls); if(text!==undefined)e.textContent=text; return e; }
function markSourceLine() {}
function inline(element,text) { element.append(text); }
''' + renderer + '''
const out=markdown('- [x] Completed\\n- [ ] Pending\\n- [X] Uppercase\\n- Ordinary bullet');
const items=out.children[0].children;
const boxes=items.slice(0,3).map(li=>li.children[0].children[0]);
console.log(JSON.stringify({checked:boxes.map(b=>b.checked), disabled:boxes.map(b=>b.disabled),
 classes:items.map(li=>li.classes), ordinary:items[3].children[0]}));
'''
    result = subprocess.run(['node', '-e', script], capture_output=True, text=True, check=True)
    value = json.loads(result.stdout)
    assert value['checked'] == [True, False, True]
    assert value['disabled'] == [True, True, True]
    assert all('task-item' in classes for classes in value['classes'][:3])
    assert 'task-item' not in value['classes'][3]
    assert value['ordinary'] == 'Ordinary bullet'


def test_modal_show_in_progress_precedes_close():
    header = presentation.PAGE.split('<div class="journal-dialog-head">', 1)[1].split('</div></div>', 1)[0]
    assert header.index('id="journal-show-source"') < header.index('id="journal-close"')


def test_overview_prioritizes_next_and_discloses_source_entries():
    page = presentation.PAGE
    overview = page.split("const overview=views.querySelector('[data-view=\"Overview\"]')", 1)[1].split('const progressView=', 1)[0]
    assert "primary.prepend(plan)" in overview
    assert overview.index("card('Next step')") < overview.index("card('Goal')")
    assert "compactText(p.next,()=>markdown(p.next),'Read full next step')" in overview
    assert "node('details',undefined,'phase-disclosure')" in overview
    assert "node('details',undefined,'excerpt-disclosure')" in page
    assert "Recorded excerpts, not a summary" in page
    assert "inline(content,item,source)" in page
    assert 'function renderFindingsCard(d)' in page
    assert "picker.id='findings-section'" in page
    assert 'picker.onchange=showSelection' in page
    assert 'Open Findings · line ' in page
    assert 'phaseSummary(p.phases,p.current)' in overview
    assert "Show recorded phases (" in overview


def test_vertical_timeline_and_plan_overview_are_in_snapshot():
    page = presentation.PAGE
    assert "more.setAttribute('aria-expanded','false')" in page
    assert "preview.hidden=!expanded;count.hidden=expanded;full.hidden=expanded" in page
    assert "node('ol',undefined,'timeline-wire')" in page
    assert "node('li',undefined,'timeline-entry')" in page
    assert "node('div',undefined,'timeline-card')" in page
    assert "button.onclick=()=>openJournal(g,button)" in page
    assert "function renderPlanOverview(plan)" in page
    assert "prepend(renderPlanOverview(p))" in page
    assert "link.href='#pwf-plan-top'" in page


def test_document_contents_is_bounded_and_uses_rendered_headings():
    page = presentation.PAGE
    assert "rendered.querySelectorAll('h3[id],h4[id],h5[id],h6[id]')" in page
    assert 'headings.slice(0,100)' in page
    assert "a.href='#'+h.id" in page
    assert "h.focus({preventScroll:true})" in page
    assert '.overview-expand{min-width:0}' in page
    assert '.plan-overview .doc{max-width:none}' in page


def test_plan_overview_source_lines_preserve_original_offsets():
    text = '''# Example
<!-- comment
### Phase 7: Pretend
-->
## Goal
One goal.
```
### Phase 8: Fake
```
## Phases
### Phase 1: Actual
- **Status:** in_progress
'''
    plan = presentation.extract_plan(text)
    lines = text.splitlines()
    assert lines[plan['section_lines']['goal']] == '## Goal'
    assert lines[plan['phases'][0]['source_line']] == '### Phase 1: Actual'
    assert len(plan['phases']) == 1
    ambiguous = presentation.extract_plan(text + '\n## Goal\nAnother goal.\n')
    assert 'goal' not in ambiguous['section_lines']


def test_timeline_staggers_wide_and_resets_for_narrow_and_print():
    page = presentation.PAGE
    assert 'grid-template-columns:repeat(2,minmax(0,1fr))' in page
    assert '.timeline-entry:nth-child(even){margin-top:100px}' in page
    assert '@media(max-width:760px)' in page
    assert '.timeline-entry:nth-child(even){margin-top:0}' in page
    assert '.timeline-entry,.timeline-entry:nth-child(even){display:block;margin:0;padding:0}' in page


def test_overview_notices_are_dismissible_without_suppressing_new_messages():
    page = presentation.PAGE
    assert 'const dismissedWarnings = new Set()' in page
    assert "if(active==='Overview'&&name!=='Overview')" in page
    assert "warnings.hidden=name!=='Overview'" in page
    assert 'if(dismissedWarnings.has(message))return' in page
    assert "node('button',undefined,'notice notice-dismiss')" in page


def test_agent_summaries_validate_sources_and_withhold_stale_claims(tmp_path):
    import hashlib
    (tmp_path / 'task_plan.md').write_text(PLAN)
    (tmp_path / 'progress.md').write_text('## Planning session\n### Actions Taken\n- Check failed under test conditions.\n')
    (tmp_path / 'findings.md').write_text('## Research Findings\n- The result is not calibrated.\n')
    progress = (tmp_path / 'progress.md').read_text()
    evidence = {'file': 'progress.md', 'line': 3, 'text': '- Check failed under test conditions.',
                'sha256': hashlib.sha256(progress.encode()).hexdigest()}
    artifact = {'version': 1, 'items': [
        {'placement': 'overview', 'category': 'failure', 'text': 'The check failed.', 'sources': [evidence]},
        {'placement': 'timeline', 'category': 'observation', 'text': 'Initial check', 'timeline_line': 3, 'sources': [evidence]},
    ]}
    path = tmp_path / 'presentation-summary.json'
    path.write_text(json.dumps(artifact))
    result = presentation.collect(tmp_path, tmp_path)['agent_summaries']
    assert [item['state'] for item in result['items']] == ['current', 'current']
    assert result['items'][0]['sources'][0]['text'] == evidence['text']
    assert result['items'][1]['timeline_line'] == 3
    assert b'Agent-authored briefing' in presentation.page(presentation.collect(tmp_path, tmp_path))
    # An unrelated edit to the same source may change context; fail closed even if the quote matches.
    (tmp_path / 'progress.md').write_text(progress + '\nChanged surrounding context.\n')
    result = presentation.collect(tmp_path, tmp_path)['agent_summaries']
    assert all(item['state'] == 'stale' and item['text'] == '' and item['sources'] == [] for item in result['items'])
    (tmp_path / 'progress.md').unlink()
    assert presentation.collect(tmp_path, tmp_path)['agent_summaries']['items'][0]['state'] == 'unavailable'


def test_agent_summaries_reject_bad_shapes_and_timeline_mismatches(tmp_path):
    import hashlib
    (tmp_path / 'task_plan.md').write_text(PLAN)
    (tmp_path / 'progress.md').write_text('## Planning session\n### Actions Taken\n- One action.\n')
    data = presentation.collect(tmp_path, tmp_path)
    summary = {'name': 'presentation-summary.json', 'state': 'readable', 'text': '', 'modified': None}
    def validate(payload):
        summary['text'] = json.dumps(payload)
        return presentation.agent_summaries(summary, data['documents'], data['timeline'])
    assert validate({'version': True, 'items': []})['state'] == 'invalid'
    assert validate({'version': 1, 'items': [None] * 31})['state'] == 'invalid'
    assert validate({'version': 1, 'items': [{'category': [], 'placement': 'overview', 'text': 'x', 'sources': []}]})['items'][0]['state'] == 'invalid'
    source = {'file': 'progress.md', 'line': 3, 'text': '- One action.',
              'sha256': hashlib.sha256((tmp_path / 'progress.md').read_text().encode()).hexdigest()}
    invalid_line = {'category': 'observation', 'placement': 'timeline', 'text': 'Action', 'timeline_line': 2, 'sources': [source]}
    assert validate({'version': 1, 'items': [invalid_line]})['items'][0]['state'] == 'invalid'
    source['text'] = '- One action. altered'
    invalid_line['timeline_line'] = 3
    assert validate({'version': 1, 'items': [invalid_line]})['items'][0]['state'] == 'stale'
    assert validate({'version': 1, 'items': [{'category': 'failure', 'placement': 'overview', 'text': '<script>alert(1)</script>', 'sources': [source]}]})['items'][0]['state'] == 'stale'


def test_summary_changes_are_quarantined_when_live_refresh_is_deferred():
    assert 'function quarantineSummaries()' in presentation.PAGE
    assert "document.querySelectorAll('.summary-item').forEach(item=>{item.hidden=true})" in presentation.PAGE
    assert 'JSON.stringify(lastData.agent_summaries)!==JSON.stringify(data.agent_summaries)' in presentation.PAGE


def test_agent_summary_text_is_not_injected_as_html(tmp_path):
    import hashlib
    (tmp_path / 'task_plan.md').write_text(PLAN)
    source = '- Actual recorded evidence.\n'
    (tmp_path / 'findings.md').write_text(source)
    (tmp_path / 'progress.md').write_text('')
    artifact = {'version': 1, 'items': [{'placement': 'overview', 'category': 'observation',
        'text': '</script><script>alert(1)</script>', 'sources': [{'file': 'findings.md', 'line': 1,
        'text': source.rstrip('\n'), 'sha256': hashlib.sha256(source.encode()).hexdigest()}]}]}
    (tmp_path / 'presentation-summary.json').write_text(json.dumps(artifact))
    data = presentation.collect(tmp_path, tmp_path)
    assert data['agent_summaries']['items'][0]['state'] == 'current'
    html = presentation.page(data).decode()
    assert '</script><script>alert(1)</script>' not in html
    assert "node('p',item.text)" in html


def test_conflicting_summary_requires_distinct_evidence_and_reports_stale_sources(tmp_path):
    import hashlib
    (tmp_path / 'task_plan.md').write_text(PLAN)
    p = '## Planning session\n### Actions Taken\n- A check failed.\n'
    f = '## Research Findings\n- A later check passed.\n'
    (tmp_path / 'progress.md').write_text(p)
    (tmp_path / 'findings.md').write_text(f)
    def ref(file, line, quote, text):
        return {'file': file, 'line': line, 'text': quote, 'sha256': hashlib.sha256(text.encode()).hexdigest()}
    first = ref('progress.md', 3, '- A check failed.', p)
    second = ref('findings.md', 2, '- A later check passed.', f)
    item = {'placement': 'timeline', 'category': 'conflict', 'text': 'The recorded checks have different outcomes.', 'timeline_line': 3, 'sources': [first, second]}
    path = tmp_path / 'presentation-summary.json'
    path.write_text(json.dumps({'version': 1, 'items': [item]}))
    data = presentation.collect(tmp_path, tmp_path)
    got = data['agent_summaries']['items'][0]
    assert got['state'] == 'current' and got['category'] == 'conflict'
    assert [s['state'] for s in got['source_states']] == ['current', 'current']
    html = presentation.page(data).decode()
    assert 'Needs review · Conflicting evidence · Agent-authored' in html
    assert "item.category==='conflict'" in html
    assert "items.sort((a,b)=>(b.category==='conflict'?1:0)-(a.category==='conflict'?1:0))" in html
    assert '.summary-conflict' in html
    (tmp_path / 'findings.md').write_text(f + '\nChanged context.\n')
    got = presentation.collect(tmp_path, tmp_path)['agent_summaries']['items'][0]
    assert got['state'] == 'stale' and got['text'] == '' and got['sources'] == []
    assert [s['state'] for s in got['source_states']] == ['current', 'stale']
    assert got['source_states'][1] == {'file': 'findings.md', 'line': 2, 'state': 'stale'}
    (tmp_path / 'progress.md').unlink()
    got = presentation.collect(tmp_path, tmp_path)['agent_summaries']['items'][0]
    assert got['state'] == 'unavailable'
    assert [s['state'] for s in got['source_states']] == ['unavailable', 'stale']
    item['sources'] = [first, first]
    path.write_text(json.dumps({'version': 1, 'items': [item]}))
    assert presentation.collect(tmp_path, tmp_path)['agent_summaries']['items'][0]['state'] == 'invalid'


def test_conflict_summary_displays_and_navigates_to_each_source_passage():
    import shutil
    if not shutil.which('node'):
        pytest.skip('Node.js is needed to exercise source-linked summaries')
    code = presentation.PAGE.split('function summaryEvidence(', 1)[1].split('\nfunction actionExcerpt(', 1)[0]
    refs = [
        {'file': 'task_plan.md', 'line': 13, 'text': 'Current phase passage.'},
        {'file': 'task_plan.md', 'line': 22, 'text': 'Sequencing passage.'},
    ]
    item = {'state': 'current', 'placement': 'overview', 'category': 'conflict',
            'text': 'Review the differing phase statements.', 'sources': refs}
    observation = {'state': 'current', 'placement': 'overview', 'category': 'observation',
                   'text': 'A recorded observation.', 'sources': refs[:1]}
    bundle = {'state': 'loaded', 'items': [observation, item]}
    script = r'''
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.text='';this.className='';this.dataset={};this.classList={add:value=>{this.className+=' '+value;}};}
  append(...items){this.children.push(...items);}
  get textContent(){return this.text+this.children.map(x=>x.textContent||'').join('');}
  set textContent(value){this.text=String(value);this.children=[];}
}
function node(tag,text,cls){const e=new Element(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;}
function card(title){const e=node('section',undefined,'card');e.append(node('h2',title));return e;}
function showTab(view){opened.push(view);}
const SNAPSHOT=false;
const opened=[],targets=JSON.parse(process.argv[1]).sources.map(ref=>({dataset:{sourceLine:String(ref.line-1)},focus(){opened.push(Number(this.dataset.sourceLine)+1)},scrollIntoView(){}}));
function $(selector){return selector==='#pwf-plan-top'?{querySelectorAll(){return targets}}:null;}
const document={getElementById(){return null}};
''' + 'function summaryEvidence(' + code + r'''
const item=JSON.parse(process.argv[1]),bundle=JSON.parse(process.argv[2]),row=summaryItem(item),evidence=row.children[2],links=evidence.children.slice(1),overview=renderSummaries(bundle),grid=overview.children.find(x=>x.className.includes('summary-grid'));
for(const block of links)block.children[0].onclick();
console.log(JSON.stringify({label:row.children[0].textContent,links:links.map(x=>x.children[0].textContent),quotes:links.map(x=>x.children[1].textContent),opened,order:grid.children.map(x=>x.children[0].textContent)}));
'''
    result = subprocess.run(['node', '-e', script, json.dumps(item), json.dumps(bundle)], capture_output=True, text=True, check=True)
    value = json.loads(result.stdout)
    assert value['label'] == 'Needs review · Conflicting evidence · Agent-authored'
    assert value['links'] == ['Open task_plan.md at line 13', 'Open task_plan.md at line 22']
    assert value['quotes'] == [ref['text'] for ref in refs]
    assert value['opened'] == ['Plan', 13, 'Plan', 22]
    assert value['order'] == ['Needs review · Conflicting evidence · Agent-authored', 'Observation · Agent-authored']


def test_summary_snapshot_and_unrendered_source_disclose_limits():
    assert 'passages were checked against the included files at export' in presentation.PAGE
    assert 'Exact line is not available in the rendered view.' in presentation.PAGE
    assert "node('p',source.file+' · line '+source.line+' · '+source.state" in presentation.PAGE


def test_summary_artifact_is_optional_and_rejects_symlinks_and_oversize(tmp_path):
    (tmp_path / 'task_plan.md').write_text(PLAN)
    path = tmp_path / 'presentation-summary.json'
    assert presentation.collect(tmp_path, tmp_path)['agent_summaries']['state'] == 'missing'
    target = tmp_path / 'elsewhere.json'
    target.write_text('{"version":1,"items":[]}')
    path.symlink_to(target)
    assert presentation.collect(tmp_path, tmp_path)['agent_summaries']['state'] == 'unreadable'
    path.unlink()
    path.write_bytes(b'x' * (presentation.MAX_FILE + 1))
    assert presentation.collect(tmp_path, tmp_path)['agent_summaries']['state'] == 'unreadable'


def test_summary_bom_hash_and_line_sensitive_source(tmp_path):
    import hashlib
    (tmp_path / 'task_plan.md').write_text(PLAN)
    text = '## Research Findings\n- First line.\n- Second line.\n'
    (tmp_path / 'findings.md').write_bytes(b'\xef\xbb\xbf' + text.encode())
    source = {'file': 'findings.md', 'line': 2, 'text': '- First line.\n- Second line.',
              'sha256': hashlib.sha256(text.encode()).hexdigest()}
    item = {'placement': 'overview', 'category': 'observation', 'text': 'Two observations.', 'sources': [source]}
    (tmp_path / 'presentation-summary.json').write_text(json.dumps({'version': 1, 'items': [item]}))
    result = presentation.collect(tmp_path, tmp_path)['agent_summaries']['items'][0]
    assert result['state'] == 'current' and result['sources'][0]['text'] == source['text']
    source['line'] = 1
    (tmp_path / 'presentation-summary.json').write_text(json.dumps({'version': 1, 'items': [item]}))
    result = presentation.collect(tmp_path, tmp_path)['agent_summaries']['items'][0]
    assert result['state'] == 'stale' and result['text'] == ''


def test_overview_briefing_uses_responsive_full_width_grid():
    page = presentation.PAGE
    assert "node('div',undefined,'summary-grid')" in page
    assert '.summary-grid{display:flex;flex-wrap:wrap' in page
    assert 'flex:1 1 300px' in page
    assert 'grid.append(primary);if(authored)grid.append(authored);grid.append(secondary)' in page
    assert '@media(max-width:700px)' in page


def test_snapshot_export_offers_persistent_direct_and_manual_paths():
    import shutil
    if not shutil.which('node'):
        pytest.skip('Node.js is needed to exercise the browser-side export')
    code = presentation.PAGE.split('let snapshotUrl = null, snapshotDownloadUrl = null, markdownUrl = null;', 1)[1].split("$('#security-state')", 1)[0]
    js = r'''
const nodes = {};
for (const id of ['#export', '#export-close', '#export-select', '#export-panel', '#export-download', '#export-open', '#export-text', '#freshness', '#export-md', '#markdown-close', '#markdown-download', '#markdown-panel']) {
  nodes[id] = {hidden:false, value:'', href:'', disabled:false, focus(){this.focused=true}, select(){this.selected=true}, removeAttribute(name){delete this[name]}};
}
const $ = id => nodes[id]; let key = 'private-test-key', requests=[], revoked=[], n=0, fail=false;
const URL = {createObjectURL:()=>`blob:test-${++n}`, revokeObjectURL:u=>revoked.push(u)};
async function fetch(url,options){requests.push({url,options});return fail?{ok:false,status:401}:{ok:true,text:async()=>'<html>snapshot content</html>'};}
let snapshotUrl = null, snapshotDownloadUrl = null, markdownUrl = null;
''' + code + r'''
(async()=>{
  await nodes['#export'].onclick();
  const first = nodes['#export-download'].href;
  const output={first,open:nodes['#export-open'].href,text:nodes['#export-text'].value,visible:!nodes['#export-panel'].hidden,requests:requests.slice()};
  nodes['#export-select'].onclick();output.selected=nodes['#export-text'].selected;
  await nodes['#export'].onclick();output.second=nodes['#export-download'].href;
  nodes['#export-close'].onclick();output.revoked=revoked;output.closed=nodes['#export-panel'].hidden;output.cleared=nodes['#export-text'].value;
  fail=true;await nodes['#export'].onclick();output.error=nodes['#freshness'].textContent;output.enabled=!nodes['#export'].disabled;
  console.log(JSON.stringify(output));
})().catch(e=>{console.error(e);process.exit(1)});
'''
    result = subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True)
    out = json.loads(result.stdout)
    assert out['first'] == 'blob:test-2' and out['open'] == 'blob:test-1'
    assert out['visible'] and out['text'] == '<html>snapshot content</html>' and out['selected']
    assert out['second'] == 'blob:test-4' and out['revoked'] == ['blob:test-1', 'blob:test-2', 'blob:test-3', 'blob:test-4']
    assert out['closed'] and out['cleared'] == '' and out['enabled'] and '401' in out['error']
    assert all(r['url'] == 'snapshot' and r['options']['headers']['X-Planman-Key'] == 'private-test-key' for r in out['requests'])
    assert 'id="export-download" download="planman-briefing.html"' in presentation.PAGE
    assert 'id="export-open" target="_blank" rel="noopener noreferrer"' in presentation.PAGE
    assert 'id="export-text" readonly' in presentation.PAGE
