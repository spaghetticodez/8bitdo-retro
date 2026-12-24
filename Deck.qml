pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell.Io
import qs.Commons as C
import qs.Ui as Ui

Column {
  id: deck
  spacing: C.Style.space(10)
  property string device: "keyboard"
  property var links: ({})
  property var details: null
  property var draft: []
  property int chosen: 0
  property bool failed: false
  property bool accessDenied: false
  property bool showHelp: false
  // Apply (docs/apply.md): mode of the running helper, the plan it returned and the tokens it was made from.
  property string mode: "read"
  property var plan: null
  property var planTokens: []
  property string note: ""
  readonly property bool busy: worker.running
  readonly property bool keys: device === "keyboard"
  readonly property var labels: keys ? ["builtA", "builtB", "superA", "superB"] : ["front", "rear"]
  readonly property var slotIds: ["A", "B", "K1", "K2"]
  readonly property string connection: links[device] || "absent"
  readonly property bool dirty: details !== null && draft.join() !== details.slots.join()
  readonly property bool conflict: draft.some((v, i) => v > 0 && draft.indexOf(v) !== i)
  readonly property var changes: !dirty ? [] : draft.map((v, i) => i).filter(i => draft[i] !== details.slots[i])
  readonly property bool canApply: keys && connection === "wired" && dirty && !conflict && !busy
    && details.profile !== "" && changes.every(i => details.slots[i] >= 0)
  C.Translations { id: tr; directory: Qt.resolvedUrl("i18n") }

  function clearDraft() {
    chosen = 0
    plan = null
    draft = details ? details.slots.slice() : []
  }
  function selectDevice(kind) {
    if (busy || kind === device) return
    device = kind
    resetRead()
  }
  function resetRead() {
    details = null
    failed = false
    accessDenied = false
    showHelp = false
    note = ""
    planTokens = []
    clearDraft()
  }
  function preview(n) {
    if (!details || busy || !Number.isInteger(n) || n < 13 || n > 24) return
    const next = draft.slice()
    next[chosen] = n
    draft = next
    plan = null
  }
  function target(n) {
    return n > 0 ? "F" + n : tr.t(n === 0 ? "none" : "other")
  }
  function helper(args) {
    const path = decodeURIComponent(String(Qt.resolvedUrl("reader.py")).replace(/^file:\/\//, ""))
    worker.command = ["/usr/bin/python3", "-EsB", path].concat(args)
    worker.running = true
  }
  function run(action) {
    if (busy || (action !== "scan" && (action !== device || connection !== "wired"))) return
    resetRead()
    mode = "read"
    helper([action])
  }
  function requestPlan() {
    if (!canApply) return
    const tokens = changes.map(i => slotIds[i] + ":" + details.slots[i] + ":" + draft[i])
    plan = null
    note = ""
    planTokens = tokens
    mode = "plan"
    helper(["plan"].concat(tokens))
  }
  function confirmApply() {
    if (busy || !plan || !planTokens.length) return
    const action = mode === "undoplan" ? "undo" : "apply"
    plan = null
    mode = action
    helper([action].concat(planTokens))
  }
  function requestUndo() {
    if (busy || !keys || connection !== "wired" || !details || dirty) return
    plan = null
    note = ""
    planTokens = []
    mode = "undoplan"
    helper(["undoplan"])
  }
  function cancelPlan() {
    plan = null
    planTokens = []
  }
  function validKeyboard(d) {
    return d && typeof d.profile === "string" && d.profile.length <= 28 && !/[<>]/.test(d.profile)
      && Array.isArray(d.slots) && d.slots.length === 4
      && d.slots.every(n => Number.isInteger(n) && (n === -1 || n === 0 || (n >= 13 && n <= 24)))
  }
  function receive(raw) {
    try {
      if (raw.length > 1024) throw Error()
      const value = JSON.parse(raw)
      const states = ["wired", "receiver", "absent", "ambiguous"]
      if (!states.includes(value.keyboard) || !states.includes(value.mouse)) throw Error()
      const d = value.data
      if (d !== undefined) {
        if (value[device] !== "wired" || !Array.isArray(d.slots) || d.slots.length !== labels.length
            || !d.slots.every(n => Number.isInteger(n) && (n === -1 || n === 0 || (n >= 13 && n <= 24)))) throw Error()
        if (keys ? !validKeyboard(d)
                 : ![d.dpi,d.hz,d.lift].every(n => Number.isInteger(n) && n > 0 && n <= 26000)
                   || typeof d.version !== "string" || !/^\d{1,3}\.\d{2,3}$/.test(d.version)) throw Error()
      }
      links = {keyboard: value.keyboard, mouse: value.mouse}
      details = d || null
      failed = false
    } catch (e) {
      details = null
      links = ({})
      failed = true
    }
    clearDraft()
  }
  function receiveChange(code, raw) {
    let value = null
    try { if (raw.length <= 2048) value = JSON.parse(raw) } catch (e) {}
    const reason = value && typeof value.reason === "string" && /^[a-z ]{1,40}$/.test(value.reason) ? value.reason : "failed"
    const packet = /^52 fa 03 0c 00 aa 09 71 (6c|6d|74|75) 07 00 [0-9a-f]{2}$/
    const fkeyOk = n => Number.isInteger(n) && (n === -1 || n === 0 || (n >= 13 && n <= 24))
    if (mode === "undoplan") {
      const ok = code === 0 && value && typeof value.backup === "string" && /^popup-apply-[a-z0-9_]{8}$/.test(value.backup)
        && Array.isArray(value.plan) && value.plan.length >= 1 && value.plan.length <= 4
        && value.plan.every(p => p && slotIds.includes(p.slot) && fkeyOk(p.from) && fkeyOk(p.to)
          && typeof p.pair === "string" && /^(6c|6d|74|75):[0-9a-f]{2}:[0-9a-f]{2}$/.test(p.pair)
          && packet.test(p.packet) && p.packet.endsWith(p.pair.slice(0, 2) + " 07 00 " + p.pair.slice(6)))
      plan = ok ? value.plan : null
      planTokens = ok ? [value.backup].concat(value.plan.map(p => p.pair)) : []
      if (!ok) note = tr.t("refused").arg(reason)
      return
    }
    if (mode === "plan") {
      const ok = code === 0 && value && Array.isArray(value.plan) && value.plan.length === planTokens.length
        && value.plan.every((p, i) => p && planTokens[i] === p.slot + ":" + p.from + ":" + p.to && packet.test(p.packet))
      plan = ok ? value.plan : null
      if (!ok) { planTokens = []; note = tr.t("refused").arg(reason) }
      return
    }
    // apply / undo: always show what the device reports afterwards, never the draft
    const done = mode === "undo" ? value && value.restored === true : value && value.applied === true
    const backup = value && typeof value.backup === "string" && /^\/[\w\/.\-]{1,200}$/.test(value.backup) ? value.backup : ""
    planTokens = []
    if (value && value.data !== undefined && validKeyboard(value.data)) {
      details = value.data
      clearDraft()
    } else {
      details = null
      clearDraft()
    }
    if (done && code === 0) note = tr.t(mode === "undo" ? "undone" : "written").arg(backup)
    else if (value && Number.isInteger(value.written)) note = tr.t("partial").arg(value.written).arg(backup)
    else note = tr.t("refused").arg(reason)
  }
  function finish(code, raw) {
    // Only the helper's exact pre-exchange refusal can replace a change result.
    if (code === 1 && connection === "wired" && raw.length <= 1024) {
      let value = null
      try { value = JSON.parse(raw) } catch (e) {}
      if (value && value.error === true && value.reason === "device access denied" && Object.keys(value).length === 2) {
        resetRead()
        accessDenied = true
        return
      }
    }
    if (mode === "read") receive(code === 0 ? raw : "")
    else receiveChange(code, raw)
  }
  Process {
    id: worker
    stdout: StdioCollector { id: result; waitForEnd: true }
    stderr: StdioCollector { waitForEnd: true }
    onExited: function(code, status) {
      deck.finish(status === 0 ? code : -1, result.text)
    }
  }
  Component.onCompleted: run("scan")

  component Caption: Text {
    textFormat: Text.PlainText
    color: C.Color.popups.text
    font.family: C.Style.font.family
    font.pixelSize: C.Style.font.body
    elide: Text.ElideRight
  }
  component Rule: Rectangle {
    width: parent.width
    height: 1
    color: C.Color.popups.text
    opacity: 0.18
  }
  RowLayout {
    width: parent.width
    Grid {
      columns: 3
      spacing: C.Style.space(2)
      Repeater {
        model: 6
        Rectangle {
          required property int index
          width: C.Style.space(6)
          height: width
          radius: C.Style.space(1)
          color: C.Color.accent
          opacity: [0.35, 0.65, 1, 1, 0.65, 0.35][index]
        }
      }
    }
    Caption { text: tr.t("title"); font.bold: true; font.pixelSize: C.Style.font.subtitle; Layout.fillWidth: true }
    Caption { text: tr.t("mode"); color: C.Color.accent; font.bold: true }
    Ui.Button { text: tr.t("scan"); enabled: !deck.busy; onClicked: deck.run("scan") }
  }
  RowLayout {
    width: parent.width
    Repeater {
      model: ["keyboard", "mouse"]
      delegate: Ui.Button {
        required property string modelData
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        selected: deck.device === modelData
        bordered: true
        enabled: !deck.busy
        text: tr.t(modelData) + (deck.links[modelData] ? " · " + tr.t(deck.links[modelData]) : "")
        onClicked: deck.selectDevice(modelData)
      }
    }
  }
  RowLayout {
    width: parent.width
    Caption {
      Layout.fillWidth: true
      wrapMode: Text.Wrap
      elide: Text.ElideNone
      text: deck.busy ? tr.t(deck.mode === "apply" ? "writing" : "busy") : deck.failed ? tr.t("failed")
        : deck.accessDenied ? tr.t("denied").arg(tr.t(deck.device))
        : deck.connection !== "wired" ? tr.t(deck.connection === "receiver" ? "adapter" : deck.connection === "ambiguous" ? "multiple" : "connect")
        : !deck.details ? tr.t("ready") : deck.keys ? tr.t("profile").arg(deck.details.profile || tr.t("unnamed"))
        : tr.t("stats").arg(C.I18n.formatNumber(deck.details.dpi)).arg(C.I18n.formatNumber(deck.details.hz)).arg(C.I18n.formatNumber(deck.details.lift)).arg(deck.details.version)
    }
    Ui.Button {
      visible: deck.connection === "wired" && !deck.failed
      enabled: !deck.busy
      text: tr.t("read")
      bordered: true
      onClicked: deck.run(deck.device)
    }
  }
  Ui.Button {
    visible: deck.accessDenied
    text: tr.t(deck.showHelp ? "hideHelp" : "accessHelp")
    onClicked: deck.showHelp = !deck.showHelp
  }
  Column {
    width: parent.width
    visible: deck.accessDenied && deck.showHelp
    spacing: C.Style.space(8)
    Rule {}
    Repeater {
      model: [tr.t("accessFirst"), tr.t("accessPackage"), tr.t("accessMenu"), tr.t("accessRetry")]
      delegate: Caption {
        required property string modelData
        required property int index
        width: deck.width
        wrapMode: Text.Wrap
        elide: Text.ElideNone
        text: modelData
        font.bold: index === 2
      }
    }
  }
  Caption {
    width: parent.width
    visible: deck.note !== ""
    wrapMode: Text.WrapAnywhere
    elide: Text.ElideNone
    color: C.Color.accent
    text: deck.note
  }
  Column {
    width: parent.width
    visible: deck.details !== null
    spacing: C.Style.space(6)
    Rule {}
    RowLayout {
      width: parent.width
      Caption { Layout.fillWidth: true; text: tr.t("current"); opacity: 0.7 }
      Caption { Layout.preferredWidth: C.Style.space(72); text: tr.t("original"); horizontalAlignment: Text.AlignHCenter }
      Caption { Layout.preferredWidth: C.Style.space(80); text: tr.t("draft"); horizontalAlignment: Text.AlignHCenter; color: C.Color.accent }
    }
    Repeater {
      model: deck.details ? deck.labels : []
      delegate: RowLayout {
        id: line
        required property int index
        required property string modelData
        width: parent.width
        Ui.Button {
          Layout.fillWidth: true
          leftAlign: true
          enabled: !deck.busy
          selected: deck.chosen === line.index
          text: tr.t(line.modelData)
          onClicked: { deck.chosen = line.index; deck.plan = null }
        }
        Caption {
          Layout.preferredWidth: C.Style.space(72)
          horizontalAlignment: Text.AlignHCenter
          text: deck.details ? deck.target(deck.details.slots[line.index]) : ""
        }
        Caption {
          Layout.preferredWidth: C.Style.space(80)
          horizontalAlignment: Text.AlignHCenter
          font.bold: true
          color: C.Color.accent
          text: deck.details && deck.draft[line.index] !== deck.details.slots[line.index] ? deck.target(deck.draft[line.index]) : "—"
        }
      }
    }
    Rule {}
    RowLayout {
      width: parent.width
      Caption { Layout.fillWidth: true; text: tr.t("choose").arg(tr.t(deck.labels[deck.chosen] || "builtA")); font.bold: true }
      Ui.Button { text: tr.t("reset"); enabled: deck.dirty && !deck.busy; opacity: enabled ? 1 : 0.45; onClicked: deck.clearDraft() }
    }
    GridLayout {
      width: parent.width
      columns: 6
      Repeater {
        model: 12
        delegate: Ui.Button {
          required property int index
          Layout.fillWidth: true
          horizontalPadding: C.Style.space(3)
          text: "F" + (index + 13)
          enabled: !deck.busy
          selected: deck.draft[deck.chosen] === index + 13
          bordered: true
          onClicked: deck.preview(index + 13)
        }
      }
    }
    Caption { width: parent.width; color: C.Color.accent; visible: deck.conflict; text: tr.t("conflict") }
    Caption { width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone; visible: !deck.plan; text: tr.t(deck.dirty ? (deck.keys ? "notice" : "mousenotice") : "pick") }
    Ui.Button {
      visible: deck.canApply && !deck.plan
      bordered: true
      text: tr.t("apply")
      onClicked: deck.requestPlan()
    }
    Ui.Button {
      visible: deck.keys && deck.connection === "wired" && deck.details !== null && !deck.dirty && !deck.plan && !deck.busy
      text: tr.t("undo")
      onClicked: deck.requestUndo()
    }
    Column {
      width: parent.width
      visible: deck.plan !== null
      spacing: C.Style.space(4)
      Caption { width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone; font.bold: true; text: tr.t(deck.mode === "undoplan" ? "confirmundo" : "confirm") }
      Repeater {
        model: deck.plan || []
        delegate: Column {
          required property var modelData
          width: parent.width
          Caption { text: tr.t(deck.labels[deck.slotIds.indexOf(modelData.slot)]) + ":  " + deck.target(modelData.from) + "  →  " + deck.target(modelData.to) }
          Caption { text: modelData.packet; font.family: "monospace"; opacity: 0.75 }
        }
      }
      Caption { width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone; opacity: 0.75; text: tr.t("backupfirst") }
      RowLayout {
        Ui.Button { bordered: true; text: tr.t("write"); enabled: !deck.busy; onClicked: deck.confirmApply() }
        Ui.Button { text: tr.t("cancel"); enabled: !deck.busy; onClicked: deck.cancelPlan() }
      }
    }
    Caption { width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone; visible: deck.keys; opacity: 0.75; text: tr.t("heart") }
  }
}
