// Py Design Studio <-> Monaco bridge.
// One Monaco editor instance; each open tab is a separate Monaco "model".
// Python talks to this file through window.pycode.*; this file reports back
// through the Qt WebChannel object "bridge".

const WEB_BASE = new URL('.', location.href).href;   // folder of editor.html
require.config({ paths: { vs: WEB_BASE + 'vs' } });
// Let Monaco start its background workers from the local files.
window.MonacoEnvironment = {
  getWorkerUrl: function () {
    return 'data:text/javascript;charset=utf-8,' + encodeURIComponent(
      "self.MonacoEnvironment = { baseUrl: '" + WEB_BASE + "' };" +
      "importScripts('" + WEB_BASE + "vs/base/worker/workerMain.js');");
  },
};

let editor = null;
let bridge = null;
let currentId = null;
const models = {};
const viewStates = {};
const savedVersion = {};
const lastDirty = {};

function notifyDirty(id) {
  const m = models[id];
  if (!m) return;
  const dirty = m.getAlternativeVersionId() !== savedVersion[id];
  if (lastDirty[id] !== dirty) {
    lastDirty[id] = dirty;
    if (bridge) bridge.dirtyChanged(id, dirty);
  }
}

function registerExtraLanguages() {
  // ---- Assembly (NASM style) ----
  monaco.languages.register({ id: 'nasm', extensions: ['.asm', '.s', '.nasm'], aliases: ['Assembly', 'NASM'] });
  monaco.languages.setMonarchTokensProvider('nasm', {
    ignoreCase: true,
    keywords: ['mov', 'add', 'sub', 'mul', 'imul', 'div', 'idiv', 'inc', 'dec', 'neg', 'push', 'pop',
      'call', 'ret', 'jmp', 'je', 'jne', 'jz', 'jnz', 'jg', 'jge', 'jl', 'jle', 'ja', 'jae', 'jb', 'jbe',
      'cmp', 'test', 'and', 'or', 'xor', 'not', 'shl', 'shr', 'sal', 'sar', 'rol', 'ror', 'lea',
      'syscall', 'int', 'nop', 'loop', 'leave', 'enter', 'movzx', 'movsx', 'cdq', 'cqo', 'hlt',
      'ldr', 'str', 'bl', 'b', 'svc', 'adr', 'stp', 'ldp'],
    directives: ['section', 'segment', 'global', 'extern', 'db', 'dw', 'dd', 'dq', 'resb', 'resw',
      'resd', 'resq', 'equ', 'times', 'bits', 'default', 'rel', 'byte', 'word', 'dword', 'qword',
      'ptr', 'align', 'incbin', '%define', '%include', '%macro', '%endmacro'],
    registers: /\b(r[a-d]x|e[a-d]x|[a-d][xlh]|r[sd]i|e[sd]i|[sd]il?|r[sb]p|e[sb]p|[sb]pl?|r(?:8|9|1[0-5])[dwb]?|rip|[xw](?:[12]?[0-9]|3[01])|sp|lr|pc)\b/,
    tokenizer: {
      root: [
        [/;.*$/, 'comment'],
        [/"([^"\\]|\\.)*"/, 'string'],
        [/'([^'\\]|\\.)*'/, 'string'],
        [/[A-Za-z_.$][\w.$]*:/, 'type.identifier'],
        [/@registers/, 'variable.predefined'],
        [/\b0x[0-9a-fA-F]+\b|\b[0-9][0-9a-fA-F]*h\b|\b\d+\b/, 'number'],
        [/%?[A-Za-z_.][\w.]*/, { cases: { '@keywords': 'keyword', '@directives': 'keyword.directive', '@default': 'identifier' } }],
      ],
    },
  });

  // ---- COBOL ----
  monaco.languages.register({ id: 'cobol', extensions: ['.cob', '.cbl', '.cpy'], aliases: ['COBOL'] });
  monaco.languages.setMonarchTokensProvider('cobol', {
    ignoreCase: true,
    keywords: ['identification', 'division', 'program-id', 'environment', 'data', 'working-storage',
      'section', 'procedure', 'display', 'accept', 'move', 'to', 'add', 'subtract', 'multiply',
      'divide', 'compute', 'if', 'else', 'end-if', 'perform', 'until', 'varying', 'end-perform',
      'stop', 'run', 'pic', 'picture', 'value', 'file', 'fd', 'select', 'assign', 'open', 'close',
      'read', 'write', 'evaluate', 'when', 'end-evaluate', 'goback', 'call', 'using', 'giving',
      'into', 'from', 'by', 'linkage', 'local-storage', 'author', 'input-output', 'file-control',
      'configuration', 'thru', 'through', 'not', 'and', 'or', 'exit', 'initialize', 'string',
      'unstring', 'delimited', 'size', 'inspect', 'replacing', 'occurs', 'times', 'redefines',
      'copy', 'input', 'output', 'extend', 'at', 'end', 'end-read', 'is', 'zero', 'zeros',
      'zeroes', 'space', 'spaces', 'other', 'true', 'false', 'function'],
    tokenizer: {
      root: [
        [/\*>.*$/, 'comment'],
        [/^\s{6}\*.*$/, 'comment'],
        [/"[^"]*"/, 'string'],
        [/'[^']*'/, 'string'],
        [/\b\d+(\.\d+)?\b/, 'number'],
        [/[A-Za-z][\w-]*/, { cases: { '@keywords': 'keyword', '@default': 'identifier' } }],
        [/\./, 'delimiter'],
      ],
    },
  });
}

// ---- language server plumbing ------------------------------------------------------
const lspDocs = new Set();
const pendingLsp = {};

// ---- AI line completion (Phase 10): ghost text through Monaco's inline suggestions ----
const ai = { enabled: false, delay: 400, seq: 0, pending: {} };
const sleep = ms => new Promise(r => setTimeout(r, ms));
function registerAi() {
  monaco.languages.registerInlineCompletionsProvider({ pattern: '**' }, {
    provideInlineCompletions: async (model, position, context, token) => {
      const id = docIdOf(model);
      if (!ai.enabled || !bridge || !id) return { items: [] };
      const line = model.getLineContent(position.lineNumber);
      const after = line.slice(position.column - 1);
      if (!/^[\s)\]}"'`;,]*$/.test(after)) return { items: [] };      // only at the end of code on a line
      const auto = context.triggerKind === monaco.languages.InlineCompletionTriggerKind.Automatic;
      if (auto) {
        await sleep(ai.delay);
        if (token.isCancellationRequested) return { items: [] };
        if (!line.slice(0, position.column - 1).trim() && position.lineNumber > 1 &&
            !model.getLineContent(position.lineNumber - 1).trim()) return { items: [] };   // blank area: wait for typing
      }
      const full = model.getFullModelRange();
      let prefix = model.getValueInRange(new monaco.Range(1, 1, position.lineNumber, position.column));
      let suffix = model.getValueInRange(new monaco.Range(position.lineNumber, position.column,
                                                          full.endLineNumber, full.endColumn));
      prefix = prefix.slice(-6000); suffix = suffix.slice(0, 2000);
      const rid = ++ai.seq;
      const text = await new Promise(resolve => {
        ai.pending[rid] = resolve;
        token.onCancellationRequested(() => { if (ai.pending[rid]) { delete ai.pending[rid]; bridge.aiCancel(rid); resolve(''); } });
        bridge.aiComplete(rid, id, prefix, suffix);
        setTimeout(() => { if (ai.pending[rid]) { delete ai.pending[rid]; resolve(''); } }, 30000);
      });
      if (!text || token.isCancellationRequested) return { items: [] };
      // Auto-closed brackets after the cursor, e.g. "def add(|)": if the suggestion's first line already
      // closes them ("a, b):"), let it replace them; otherwise insert before them ("print(|)" + '"hi"').
      const closers = after.trim();
      const firstLine = text.split('\n')[0];
      const endCol = closers && firstLine.includes(closers) ? line.length + 1 : position.column;
      return { items: [{ insertText: text,
                         range: new monaco.Range(position.lineNumber, position.column, position.lineNumber, endCol) }] };
    },
    freeInlineCompletions() {},
    disposeInlineCompletions() {},
  });
}
const lspTimers = {};
const lspLanguages = new Set();
let lspSeq = 0;
const KIND_NAMES = ['Text', 'Method', 'Function', 'Constructor', 'Field', 'Variable', 'Class', 'Interface', 'Module',
  'Property', 'Unit', 'Value', 'Enum', 'Keyword', 'Snippet', 'Color', 'File', 'Reference', 'Folder', 'EnumMember',
  'Constant', 'Struct', 'Event', 'Operator', 'TypeParameter'];

function docIdOf(model) { return Object.keys(models).find(k => models[k] === model); }
function toRange(r) { return new monaco.Range(r.start.line + 1, r.start.character + 1, r.end.line + 1, r.end.character + 1); }
function toPos(p) { return { line: p.lineNumber - 1, character: p.column - 1 }; }
function docText(d) { if (!d) return undefined; return typeof d === 'string' ? d : d.value; }

function flushChange(id) {
  if (lspTimers[id]) { clearTimeout(lspTimers[id]); delete lspTimers[id]; if (bridge && models[id]) bridge.docChanged(id, models[id].getValue()); }
}
function lspChanged(id) {
  if (!lspDocs.has(id)) return;
  if (lspTimers[id]) clearTimeout(lspTimers[id]);
  lspTimers[id] = setTimeout(() => { delete lspTimers[id]; if (bridge && models[id]) bridge.docChanged(id, models[id].getValue()); }, 250);
}
function lspCall(model, method, params) {
  const id = docIdOf(model);
  if (!id || !bridge || !lspDocs.has(id)) return Promise.resolve(null);
  flushChange(id);
  return new Promise(resolve => {
    const rid = ++lspSeq;
    pendingLsp[rid] = resolve;
    bridge.lspRequest(rid, id, method, JSON.stringify(params || {}));
    setTimeout(() => { if (pendingLsp[rid]) { delete pendingLsp[rid]; resolve(null); } }, 15000);
  });
}
function hoverContents(c) {
  if (!c) return [];
  if (Array.isArray(c)) return c.flatMap(hoverContents);
  if (typeof c === 'string') return [{ value: c }];
  if (c.kind) return [{ value: c.value }];
  if (c.language) return [{ value: '```' + c.language + '\n' + c.value + '\n```' }];
  return [];
}
function registerLsp(lang, triggers, sigTriggers, f) {
  if (lspLanguages.has(lang)) return;
  lspLanguages.add(lang);
  const L = monaco.languages;
  if (f.completion) L.registerCompletionItemProvider(lang, {
    triggerCharacters: triggers,
    provideCompletionItems: async (model, position, context) => {
      const res = await lspCall(model, 'textDocument/completion', { position: toPos(position),
        context: context.triggerCharacter ? { triggerKind: 2, triggerCharacter: context.triggerCharacter } : { triggerKind: 1 } });
      if (!res) return { suggestions: [] };
      const items = Array.isArray(res) ? res : (res.items || []);
      const word = model.getWordUntilPosition(position);
      const wordRange = new monaco.Range(position.lineNumber, word.startColumn, position.lineNumber, word.endColumn);
      return { incomplete: !!res.isIncomplete, suggestions: items.map(it => {
        const te = it.textEdit;
        const range = te ? toRange(te.range || te.insert) : wordRange;
        return { label: it.label, kind: L.CompletionItemKind[KIND_NAMES[(it.kind || 1) - 1]] ?? L.CompletionItemKind.Text,
                 detail: it.detail, documentation: docText(it.documentation) ? { value: docText(it.documentation) } : undefined,
                 insertText: (te && te.newText) || it.insertText || it.label,
                 insertTextRules: it.insertTextFormat === 2 ? L.CompletionItemInsertTextRule.InsertAsSnippet : 0,
                 range, sortText: it.sortText, filterText: it.filterText };
      }) };
    },
  });
  if (f.hover) L.registerHoverProvider(lang, {
    provideHover: async (model, position) => {
      const res = await lspCall(model, 'textDocument/hover', { position: toPos(position) });
      if (!res || !res.contents) return null;
      const contents = hoverContents(res.contents).filter(x => x.value && x.value.trim());
      return contents.length ? { contents, range: res.range ? toRange(res.range) : undefined } : null;
    },
  });
  if (f.signature) L.registerSignatureHelpProvider(lang, {
    signatureHelpTriggerCharacters: sigTriggers.length ? sigTriggers : ['(', ','],
    provideSignatureHelp: async (model, position) => {
      const res = await lspCall(model, 'textDocument/signatureHelp', { position: toPos(position) });
      if (!res || !res.signatures || !res.signatures.length) return null;
      return { value: { activeSignature: res.activeSignature || 0, activeParameter: res.activeParameter || 0,
        signatures: res.signatures.map(sg => ({ label: sg.label, documentation: docText(sg.documentation),
          parameters: (sg.parameters || []).map(p => ({ label: p.label, documentation: docText(p.documentation) })) })) },
        dispose() {} };
    },
  });
  if (f.definition) L.registerDefinitionProvider(lang, {
    provideDefinition: async (model, position) => {
      const res = await lspCall(model, 'textDocument/definition', { position: toPos(position) });
      return res ? { uri: model.uri, range: toRange(res.range) } : null;    // other files are opened by Py Design Studio
    },
  });
  if (f.references) L.registerReferenceProvider(lang, {
    provideReferences: async (model, position) => {
      const res = await lspCall(model, 'textDocument/references', { position: toPos(position) });
      return (res || []).map(l => ({ uri: model.uri, range: toRange(l.range) }));
    },
  });
  if (f.rename) L.registerRenameProvider(lang, {
    provideRenameEdits: async (model, position, newName) => {
      await lspCall(model, 'textDocument/rename', { position: toPos(position), newName });
      return { edits: [] };                                                // Py Design Studio applies the edits in every file
    },
  });
  if (f.format) L.registerDocumentFormattingEditProvider(lang, {
    provideDocumentFormattingEdits: async (model, options) => {
      const res = await lspCall(model, 'textDocument/formatting', { options: { tabSize: options.tabSize, insertSpaces: options.insertSpaces } });
      return (res || []).map(e => ({ range: toRange(e.range), text: e.newText }));
    },
  });
}

// ---- breakpoints -------------------------------------------------------------------------
const bpDecos = {};
const bpTimers = {};
let execDeco = null;
function bpDecoration(line) {
  return { range: new monaco.Range(line, 1, line, 1),
           options: { glyphMarginClassName: 'pycode-bp', glyphMarginHoverMessage: { value: 'Breakpoint (click to remove)' },
                      stickiness: monaco.editor.TrackedRangeStickiness.NeverGrowsWhenTypingAtEdges } };
}
function bpLines(id) {
  const m = models[id];
  if (!m || !bpDecos[id]) return [];
  return [...new Set(bpDecos[id].map(d => m.getDecorationRange(d)).filter(r => r).map(r => r.startLineNumber))].sort((a, b) => a - b);
}
function sendBps(id) { if (bridge) bridge.breakpointsChanged(id, JSON.stringify(bpLines(id))); }
function toggleBp(id, line) {
  const m = models[id];
  if (!m) return;
  const lines = new Set(bpLines(id));
  if (lines.has(line)) lines.delete(line); else lines.add(line);
  bpDecos[id] = m.deltaDecorations(bpDecos[id] || [], [...lines].map(l => bpDecoration(l)));
  sendBps(id);
}
function bpEdited(id) {
  if (!bpDecos[id] || !bpDecos[id].length) return;
  if (bpTimers[id]) clearTimeout(bpTimers[id]);
  bpTimers[id] = setTimeout(() => sendBps(id), 400);
}

window.pycode = {
  open(id, content, lang) {
    if (models[id]) { this.show(id); return; }
    const m = monaco.editor.createModel(content, lang || 'plaintext');
    models[id] = m;
    savedVersion[id] = m.getAlternativeVersionId();
    lastDirty[id] = false;
    m.onDidChangeContent(() => { notifyDirty(id); lspChanged(id); bpEdited(id); });
    this.show(id);
  },
  show(id) {
    const m = models[id];
    if (!m) return;
    if (currentId && models[currentId] && currentId !== id) viewStates[currentId] = editor.saveViewState();
    if (editor.getModel() !== m) editor.setModel(m);
    if (viewStates[id]) editor.restoreViewState(viewStates[id]);
    currentId = id;
    editor.focus();
    const p = editor.getPosition();
    if (p && bridge) bridge.cursorMoved(p.lineNumber, p.column);
  },
  close(id) {
    const m = models[id];
    if (!m) return;
    if (currentId === id) { editor.setModel(null); currentId = null; }
    m.dispose();
    delete models[id]; delete viewStates[id]; delete savedVersion[id]; delete lastDirty[id];
    lspDocs.delete(id); delete bpDecos[id];
  },
  setValue(id, text) {
    const m = models[id];
    if (!m) return;
    if (m.getValue() !== text) m.setValue(text);
    savedVersion[id] = m.getAlternativeVersionId();
    notifyDirty(id);
  },
  replaceAll(id, text) {          // Phase 13: the designer's changes, as an undoable edit (marks unsaved)
    const m = models[id];
    if (!m || m.getValue() === text) return;
    m.pushEditOperations([], [{ range: m.getFullModelRange(), text }], () => null);
  },
  getValue(id) {
    const m = models[id];
    return m ? m.getValue() : null;   // null = unknown document (Python refuses to save)
  },
  markSaved(id) {
    const m = models[id];
    if (!m) return;
    savedVersion[id] = m.getAlternativeVersionId();
    notifyDirty(id);
  },
  setLanguage(id, lang) {
    const m = models[id];
    if (m) monaco.editor.setModelLanguage(m, lang);
  },
  defineTheme(name, data) {
    monaco.editor.defineTheme(name, data);
  },
  setTheme(theme, background) {
    monaco.editor.setTheme(theme);
    const bg = background || (theme === 'vs' ? '#ffffff' : '#1e1e1e');
    document.body.style.background = bg;
    document.getElementById('container').style.background = bg;
  },
  setOptions(options) {
    if (editor) editor.updateOptions(options);
    if (options.tabSize) Object.values(models).forEach(m => m.updateOptions({ tabSize: options.tabSize }));
  },
  action(name) {
    if (!editor || !editor.getModel()) return;
    editor.focus();
    if (name === 'undo' || name === 'redo') { editor.trigger('pycode', name, null); return; }
    const ids = {
      find: 'actions.find',
      replace: 'editor.action.startFindReplaceAction',
      gotoLine: 'editor.action.gotoLine',
      selectAll: 'editor.action.selectAll',
      commandPalette: 'editor.action.quickCommand',
      format: 'editor.action.formatDocument',
      comment: 'editor.action.commentLine',
      suggest: 'editor.action.triggerSuggest',
    };
    const action = editor.getAction(ids[name]);
    if (action) action.run();
  },
  focus() { if (editor) editor.focus(); },

  // ---- language servers --------------------------------------------------------
  trackChanges(id, on) { if (on) lspDocs.add(id); else lspDocs.delete(id); },
  setAi(enabled, delay) { ai.enabled = !!enabled; ai.delay = delay || 400; },
  aiReply(rid, text) {
    const resolve = ai.pending[rid];
    if (resolve) { delete ai.pending[rid]; resolve(text || ''); }
  },
  selectionInfo() {
    if (!editor || !editor.getModel()) return null;
    const sel = editor.getSelection();
    return { id: currentId, text: editor.getModel().getValueInRange(sel), startLine: sel.startLineNumber,
             endLine: sel.endLineNumber, line: editor.getPosition().lineNumber };
  },
  insertText(text) {
    if (!editor || !editor.getModel()) return false;
    editor.executeEdits('pycode-ai', [{ range: editor.getSelection(), text, forceMoveMarkers: true }]);
    editor.focus();
    return true;
  },
  lspReply(rid, result) {
    const resolve = pendingLsp[rid];
    if (resolve) { delete pendingLsp[rid]; resolve(result); }
  },
  enableLsp(lang, completionTriggers, signatureTriggers, f) { registerLsp(lang, completionTriggers, signatureTriggers, f); },
  applyEdits(id, edits) {
    const m = models[id];
    if (!m) return;
    m.pushEditOperations([], edits.map(e => ({ range: toRange(e.range), text: e.newText })), () => null);
  },

  // ---- breakpoints / debugging ------------------------------------------------------
  toggleBreakpoint() {
    if (!currentId || !editor.getPosition()) return;
    toggleBp(currentId, editor.getPosition().lineNumber);
  },
  setBreakpoints(id, lines) {
    const m = models[id];
    if (!m) return;
    bpDecos[id] = m.deltaDecorations(bpDecos[id] || [], lines.map(l => bpDecoration(l)));
  },
  showExecLine(id, line) {
    this.clearExecLine();
    const m = models[id];
    if (!m) return;
    if (currentId !== id) this.show(id);
    execDeco = { id, decos: m.deltaDecorations([], [{ range: new monaco.Range(line, 1, line, 1),
      options: { isWholeLine: true, className: 'pycode-exec-line', glyphMarginClassName: 'pycode-exec-glyph' } }]) };
    editor.revealLineInCenterIfOutsideViewport(line);
  },
  clearExecLine() {
    if (execDeco && models[execDeco.id]) models[execDeco.id].deltaDecorations(execDeco.decos, []);
    execDeco = null;
  },
  reveal(id, line, col) {
    if (!models[id]) return;
    this.show(id);
    const pos = { lineNumber: line, column: col || 1 };
    editor.setPosition(pos);
    editor.revealPositionInCenter(pos);
    editor.focus();
  },
  setMarkers(id, markers, owner) {
    const m = models[id];
    if (!m) return;
    const sev = { error: monaco.MarkerSeverity.Error, warning: monaco.MarkerSeverity.Warning,
                  info: monaco.MarkerSeverity.Info };
    monaco.editor.setModelMarkers(m, owner || 'pycode-build', markers.map(p => {
      const line = Math.min(Math.max(p.line, 1), m.getLineCount());
      let endLine = p.endLine || line, endCol = p.endCol;
      if (!endCol || (endLine === line && endCol <= (p.col || 1))) endCol = m.getLineMaxColumn(line);
      return { severity: sev[p.severity] || monaco.MarkerSeverity.Info, message: p.message, source: p.source || 'build',
               startLineNumber: line, startColumn: p.col || 1, endLineNumber: endLine, endColumn: endCol };
    }));
  },
};

require(['vs/editor/editor.main'], function () {
  registerExtraLanguages();
  editor = monaco.editor.create(document.getElementById('container'), {
    model: null,
    theme: 'vs-dark',
    automaticLayout: true,
    fontSize: 14,
    minimap: { enabled: true },
    scrollBeyondLastLine: false,
    renderWhitespace: 'selection',
    bracketPairColorization: { enabled: true },
    contextmenu: true,
    glyphMargin: true,
    inlineSuggest: { enabled: true, showToolbar: 'onHover' },
  });
  registerAi();
  editor.onMouseDown(e => {
    if (e.target.type === monaco.editor.MouseTargetType.GUTTER_GLYPH_MARGIN && currentId && e.target.position) {
      toggleBp(currentId, e.target.position.lineNumber);
    }
  });
  editor.onDidChangeCursorPosition(e => {
    if (bridge) bridge.cursorMoved(e.position.lineNumber, e.position.column);
  });
  new QWebChannel(qt.webChannelTransport, channel => {
    bridge = channel.objects.bridge;
    bridge.editorReady();
  });
});
