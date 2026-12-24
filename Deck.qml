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
  property string keptBackup: ""  // backup of an unconfirmed write; survives a re-read
  readonly property bool busy: worker.running
  readonly property bool keys: device === "keyboard"
  readonly property var labels: keys ? ["builtA", "builtB", "superA", "superB"] : ["front", "rear"]
  readonly property var slotIds: ["A", "B", "K1", "K2"]
  readonly property string connection: links[device] || "absent"
  // 2.4 GHz: the mouse is read through its receiver; only its wireless rate can be written (docs/apply.md).
  property string link: ""
  readonly property bool radio: device === "mouse" && connection === "receiver"
  readonly property bool readable: connection === "wired" || radio
  readonly property bool dirty: details !== null && draft.join() !== details.slots.join()
  readonly property bool conflict: draft.some((v, i) => v > 0 && draft.indexOf(v) !== i)
  readonly property var changes: !dirty ? [] : draft.map((v, i) => i).filter(i => draft[i] !== details.slots[i])
  // Why a draft cannot be applied; shown instead of the Apply hint. Only changed fields count.
  readonly property string blocked: details === null || !(dirty || mouseDirty) ? ""
    : keys ? (details.profile === "" ? "blockedProfile" : changes.some(i => details.slots[i] < 0) ? "blockedOther" : "")
    : changes.some(i => details.slots[i] < 13) ? "blockedSide"
    : draftDpi !== details.dpi && dpiChoices.indexOf(details.dpi) < 0 ? "blockedDpi" : ""
  readonly property bool canApply: !busy && details !== null && blocked === "" && !conflict && (
    radio ? !dirty && draftDpi === details.dpi && draftHz !== details.hz
            && radioRates.indexOf(draftHz) >= 0 && radioRates.indexOf(details.hz) >= 0
    : connection !== "wired" ? false
    : keys ? dirty
         : (mouseDirty || dirty) && changes.every(i => draft[i] >= 13 && draft[i] <= 24)
           && (draftDpi === details.dpi || dpiChoices.indexOf(draftDpi) >= 0)
           && (draftHz === details.hz || rateChoices.indexOf(draftHz) >= 0))
  readonly property var dpiChoices: [800, 1200, 1600, 2400, 3200, 6400]
  readonly property var rateChoices: [250, 500, 1000, 2000, 4000, 8000]
  readonly property var radioRates: [250, 500, 1000, 2000, 4000]
  property int draftDpi: 0
  property int draftHz: 0
  readonly property bool mouseDirty: !keys && details !== null && (draftDpi !== details.dpi || draftHz !== details.hz)
  C.Translations { id: tr; directory: Qt.resolvedUrl("i18n") }

  function clearDraft() {
    chosen = 0
    plan = null
    draft = details ? details.slots.slice() : []
    draftDpi = details && Number.isInteger(details.dpi) ? details.dpi : 0
    draftHz = details && Number.isInteger(details.hz) ? details.hz : 0
  }
  function selectDevice(kind) {
    if (busy || kind === device) return
    device = kind
    keptBackup = ""
    resetRead()
  }
  function resetRead() {
    details = null
    failed = false
    accessDenied = false
    showHelp = false
    link = ""
    note = ""
    planTokens = []
    clearDraft()
  }
  function preview(n) {
    if (!details || busy || radio || !Number.isInteger(n) || n < 13 || n > 24) return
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
    if (busy || (action !== "scan" && (action !== device || !readable))) return
    resetRead()
    mode = "read"
    helper([action])
  }
  function requestPlan() {
    if (!canApply) return
    const tokens = keys
      ? changes.map(i => slotIds[i] + ":" + details.slots[i] + ":" + draft[i])
      : [].concat(draftHz !== details.hz ? ["hz:" + details.hz + ":" + draftHz] : [])
           .concat(draftDpi !== details.dpi ? ["dpi:" + details.dpi + ":" + draftDpi] : [])
           .concat(draft[0] !== details.slots[0] ? ["front:" + details.slots[0] + ":" + draft[0]] : [])
           .concat(draft[1] !== details.slots[1] ? ["rear:" + details.slots[1] + ":" + draft[1]] : [])
    plan = null
    note = ""
    planTokens = tokens
    mode = "plan"
    helper([(keys ? "plan" : "mouseplan")].concat(tokens))
  }
  function confirmApply() {
    if (busy || !plan || !planTokens.length) return
    const action = mode === "undoplan" ? "undo" : (keys ? "apply" : "mouseapply")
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
  function mousePacket(field, value) {
    const rates = {250: "0", 500: "1", 1000: "2", 2000: "3", 4000: "4", 8000: "5"}
    const stages = {800: "00 20 03", 1200: "01 b0 04", 1600: "02 40 06", 2400: "03 60 09", 3200: "04 80 0c", 6400: "05 00 19"}
    if (field === "hz" && radio)
      return radioRates.indexOf(value) < 0 ? "" : "00 01 06 0d 04 05 0" + rates[value] + " 00 00 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f 00 00"
    if (radio) return ""
    if (field === "hz" && rates[value])
      return "00 01 06 0d 04 06 0" + rates[value] + " 00 00 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f 40 1f"
    if (field === "front" || field === "rear") {
      const fn = (228 + value).toString(16)
      return "00 01 06 10 04 00 " + (field === "front" ? "05" : "06") + " " + fn + " 00 00 00"
    }
    return field === "dpi" && stages[value] ? "00 01 06 12 04 06 " + stages[value] : ""
  }
  function validShown(d) {
    if (keys) return validKeyboard(d)
    return d && Number.isInteger(d.dpi) && d.dpi > 0 && d.dpi <= 26000 && rateChoices.indexOf(d.hz) >= 0
      && (d.lift === 1 || d.lift === 2) && typeof d.version === "string" && /^\d{1,3}\.\d{2,3}$/.test(d.version)
      && Array.isArray(d.slots) && d.slots.length === 2
      && d.slots.every(n => Number.isInteger(n) && (n === -1 || n === 0 || (n >= 13 && n <= 24)))
  }
  function receive(raw) {
    try {
      if (raw.length > 1024) throw Error()
      const value = JSON.parse(raw)
      const states = ["wired", "receiver", "absent", "ambiguous"]
      if (!states.includes(value.keyboard) || !states.includes(value.mouse)) throw Error()
      const d = value.data
      const linkStates = ["linked", "off", "asleep"]
      if (value.link !== undefined && (value.mouse !== "receiver" || !linkStates.includes(value.link))) throw Error()
      if ((value.link === "linked") !== (d !== undefined && value.mouse === "receiver" && device === "mouse")) throw Error()
      if (d !== undefined) {
        if ((value[device] !== "wired" && value.link !== "linked") || !Array.isArray(d.slots) || d.slots.length !== labels.length
            || !d.slots.every(n => Number.isInteger(n) && (n === -1 || n === 0 || (n >= 13 && n <= 24)))) throw Error()
        if (keys ? !validKeyboard(d)
                 : ![d.dpi,d.hz,d.lift].every(n => Number.isInteger(n) && n > 0 && n <= 26000)
                   || typeof d.version !== "string" || !/^\d{1,3}\.\d{2,3}$/.test(d.version)) throw Error()
      }
      links = {keyboard: value.keyboard, mouse: value.mouse}
      link = value.link || ""
      details = d || null
      failed = false
    } catch (e) {
      details = null
      link = ""
      links = ({})
      failed = true
    }
    clearDraft()
  }
  function receiveChange(code, raw) {
    let value = null
    try { if (raw.length <= 32768) value = JSON.parse(raw) } catch (e) {}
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
      const mouse = !keys
      const ok = code === 0 && value && Array.isArray(value.plan) && value.plan.length === planTokens.length
        && value.plan.every((p, i) => {
          if (!p) return false
          if (!mouse) return planTokens[i] === p.slot + ":" + p.from + ":" + p.to && packet.test(p.packet)
          const parts = String(planTokens[i]).split(":")
          return parts.length === 3 && p.field === parts[0] && String(p.from) === parts[1]
            && String(p.to) === parts[2] && p.packet === mousePacket(p.field, Number(p.to))
        })
      plan = ok ? value.plan : null
      if (!ok) { planTokens = []; note = tr.t("refused").arg(reason) }
      return
    }
    // apply / undo: show only what the device reported afterwards, never the draft.
    // "written" counts acknowledged writes; only a read-back confirms a value.
    const done = mode === "undo" ? value && value.restored === true : value && value.applied === true
    // Any absolute path the helper can use, shown as plain text; control characters are refused.
    const backup = value && typeof value.backup === "string" && value.backup.length <= 4096
      && value.backup.charAt(0) === "/" && !/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/.test(value.backup) ? value.backup : ""
    const acks = value && Number.isInteger(value.written) && value.written >= 0 && value.written <= 4 ? value.written : -1
    const shown = !!(value && value.data !== undefined && validShown(value.data))
    planTokens = []
    details = shown ? value.data : null
    clearDraft()
    if (done && code === 0 && shown) {
      keptBackup = ""
      note = tr.t(mode === "undo" ? "undone" : "written").arg(backup || tr.t("nobackup"))
    } else if (acks >= 0) {
      keptBackup = backup || tr.t("nobackup")
      note = tr.t(shown ? "mismatch" : "unverified").arg(acks)
    } else if (code === 1 && value && value.error === true) {
      note = tr.t("refused").arg(reason)  // the helper refuses only before its first write
    } else note = tr.t("unknown")         // no usable answer: a write may have been sent
  }
  function finish(code, raw) {
    // Only the helper's exact pre-exchange refusal can replace a change result.
    if (code === 1 && readable && raw.length <= 1024) {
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
      text: deck.busy ? tr.t(deck.mode === "apply" || deck.mode === "mouseapply" || deck.mode === "undo" ? "writing" : "busy") : deck.failed ? tr.t("failed")
        : deck.accessDenied ? tr.t("denied").arg(tr.t(deck.device))
        : !deck.readable ? tr.t(deck.connection === "receiver" ? "adapter" : deck.connection === "ambiguous" ? "multiple" : "connect")
        : deck.link === "off" ? tr.t("radioOff") : deck.link === "asleep" ? tr.t("radioAsleep")
        : !deck.details ? tr.t(deck.radio ? "radioReady" : "ready") : deck.keys ? tr.t("profile").arg(deck.details.profile || tr.t("unnamed"))
        : tr.t("stats").arg(C.I18n.formatNumber(deck.details.dpi)).arg(C.I18n.formatNumber(deck.details.hz)).arg(C.I18n.formatNumber(deck.details.lift)).arg(deck.details.version)
          + (deck.radio ? "\n" + tr.t("radioOnly") : "")
    }
    Ui.Button {
      visible: deck.readable && !deck.failed
      enabled: !deck.busy
      text: tr.t(deck.radio ? "readRadio" : "read")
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
  Caption {
    width: parent.width
    visible: deck.keptBackup !== ""
    wrapMode: Text.WrapAnywhere
    elide: Text.ElideNone
    color: C.Color.accent
    text: tr.t("keptbackup").arg(deck.keptBackup)
  }
  Column {
    width: parent.width
    visible: deck.details !== null
    spacing: C.Style.space(6)
    Rule {}
    RowLayout {
      width: parent.width
      Caption { Layout.fillWidth: true; text: tr.t("current"); opacity: 0.7 }
      Caption { Layout.preferredWidth: C.Style.space(72); text: tr.t(deck.radio ? "originalRadio" : "original"); horizontalAlignment: Text.AlignHCenter }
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
    Rule { visible: !deck.radio }
    RowLayout {
      width: parent.width
      visible: !deck.radio
      Caption { Layout.fillWidth: true; text: tr.t("choose").arg(tr.t(deck.labels[deck.chosen] || "builtA")); font.bold: true }
      Ui.Button { text: tr.t("reset"); enabled: (deck.dirty || deck.mouseDirty) && !deck.busy; opacity: enabled ? 1 : 0.45; onClicked: deck.clearDraft() }
    }
    GridLayout {
      width: parent.width
      visible: !deck.radio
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
    Column {
      width: parent.width
      visible: !deck.keys
      spacing: C.Style.space(6)
      Caption { text: tr.t("dpiLabel"); font.bold: true; visible: !deck.radio }
      GridLayout {
        width: parent.width
        visible: !deck.radio
        columns: 6
        Repeater {
          model: deck.dpiChoices
          delegate: Ui.Button {
            required property int modelData
            Layout.fillWidth: true
            horizontalPadding: C.Style.space(3)
            text: modelData
            enabled: !deck.busy
            selected: deck.draftDpi === modelData
            bordered: true
            onClicked: { deck.draftDpi = modelData; deck.plan = null }
          }
        }
      }
      Caption { text: tr.t(deck.radio ? "rateRadio" : "rateLabel"); font.bold: true }
      GridLayout {
        width: parent.width
        columns: 6
        Repeater {
          model: deck.radio ? deck.radioRates : deck.rateChoices
          delegate: Ui.Button {
            required property int modelData
            Layout.fillWidth: true
            horizontalPadding: C.Style.space(3)
            text: modelData
            enabled: !deck.busy
            selected: deck.draftHz === modelData
            bordered: true
            onClicked: { deck.draftHz = modelData; deck.plan = null }
          }
        }
      }
    }
    Caption { width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone; visible: !deck.plan; text: tr.t(deck.blocked !== "" ? deck.blocked : deck.radio ? (deck.mouseDirty ? "mousenotice" : "radioPick") : deck.keys ? (deck.dirty ? "notice" : "pick") : ((deck.dirty || deck.mouseDirty) ? "mousenotice" : "pick")) }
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
      Caption { width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone; font.bold: true; text: tr.t(deck.mode === "undoplan" ? "confirmundo" : (deck.keys ? "confirm" : deck.radio ? "confirmRadio" : "confirmMouse")) }
      Repeater {
        model: deck.plan || []
        delegate: Column {
          required property var modelData
          width: parent.width
          Caption {
            text: modelData.field === "front" || modelData.field === "rear"
              ? tr.t(modelData.field) + ":  F" + modelData.from + "  →  F" + modelData.to
              : modelData.slot
              ? tr.t(deck.labels[deck.slotIds.indexOf(modelData.slot)]) + ":  " + deck.target(modelData.from) + "  →  " + deck.target(modelData.to)
              : modelData.from + "  →  " + modelData.to + (modelData.field === "hz" ? " Hz" : " DPI")
          }
          Caption { text: modelData.packet; font.family: "monospace"; opacity: 0.75 }
        }
      }
      Caption { width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone; opacity: 0.75; text: tr.t(deck.mode === "undoplan" ? "backupUndo" : deck.keys ? "backupfirst" : "backupMouse") }
      RowLayout {
        Ui.Button { bordered: true;      text: tr.t(deck.keys ? "write" : "writeMouse"); enabled: !deck.busy; onClicked: deck.confirmApply() }
        Ui.Button { text: tr.t("cancel"); enabled: !deck.busy; onClicked: deck.cancelPlan() }
      }
    }
    Caption { width: parent.width; wrapMode: Text.Wrap; elide: Text.ElideNone; visible: deck.keys; opacity: 0.75; text: tr.t("heart") }
  }
}
