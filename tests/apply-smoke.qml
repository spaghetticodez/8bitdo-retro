import QtQuick
import Quickshell
import qs.Commons as C

// Offscreen Apply walk-through against tests/sim_reader.py (no hardware).
ShellRoot {
  id: root
  property int phase: 0
  property string out: Quickshell.env("RETRO_OUTPUT")
  FloatingWindow {
    implicitWidth: 500
    implicitHeight: 900
    color: C.Color.background
    Rectangle {
      id: frame
      color: C.Color.popups.background
      border.color: C.Color.accent
      width: view.width + 40
      height: view.implicitHeight + 40
      anchors.centerIn: parent
      Loader {
        id: view
        x: 20; y: 20
        width: 400
        source: Quickshell.env("RETRO_DECK")
      }
    }
  }
  function capture(name) {
    frame.grabToImage(function(image) {
      if (!image.saveToFile(root.out + "/" + name + ".png")) throw Error("image capture")
      console.log("SAVED", name)
      root.phase++
    })
  }
  function fail(what) { console.log("RETRO_FAIL", what); Qt.quit() }
  Timer {
    interval: 400
    repeat: true
    running: true
    onTriggered: {
      const d = view.item
      if (!d || d.busy || root.phase % 2) return
      console.log("STEP", root.phase, d.mode, d.note)
      if (root.phase === 0) {
        if (d.connection !== "wired" || d.links.mouse !== "wired") return root.fail("scan")
        d.run("keyboard")
        root.phase = 30
      } else if (root.phase === 30) {
        if (!d.accessDenied || d.details || d.canApply || d.connection !== "wired") return root.fail("keyboard access")
        view.width = 320
        d.showHelp = true
        root.phase = 32
      } else if (root.phase === 32) {
        root.phase++
        root.capture("access")
      } else if (root.phase === 34) {
        view.width = 400
        d.selectDevice("mouse")
        if (d.accessDenied || d.showHelp || d.connection !== "wired") return root.fail("switch")
        d.run("mouse")
        root.phase = 36
      } else if (root.phase === 36) {
        if (!d.accessDenied || d.details || d.canApply) return root.fail("mouse access")
        d.run("mouse")
        root.phase = 38
      } else if (root.phase === 38) {
        if (d.accessDenied || !d.details || d.details.slots.join() !== "15,16") return root.fail("mouse recovery")
        d.selectDevice("keyboard")
        d.run("scan")
        root.phase = 40
      } else if (root.phase === 40) {
        if (d.details || d.canApply || d.showHelp) return root.fail("scan is not a read")
        d.run("keyboard")
        root.phase = 2
      } else if (root.phase === 2) {
        if (!d.details || d.details.slots.join() !== "14,13,17,18" || d.canApply) return root.fail("read")
        d.chosen = 1
        d.preview(14)
        if (!d.conflict || d.canApply) return root.fail("conflict blocks apply")
        d.clearDraft()
        d.chosen = 0
        d.preview(15)
        if (!d.canApply || d.plan) return root.fail("can apply")
        d.requestPlan()
        root.phase = 4
      } else if (root.phase === 4) {
        if (!d.plan || d.plan.length !== 1 || d.plan[0].packet !== "52 fa 03 0c 00 aa 09 71 6d 07 00 6a")
          return root.fail("plan " + JSON.stringify(d.plan) + " " + d.note)
        root.phase++
        root.capture("plan")
      } else if (root.phase === 6) {
        d.preview(16)            // a draft change drops the plan
        if (d.plan) return root.fail("plan survives draft change")
        d.preview(15)
        d.requestPlan()
        root.phase = 8
      } else if (root.phase === 8) {
        if (!d.plan) return root.fail("replan")
        d.confirmApply()
        root.phase = 10
      } else if (root.phase === 10) {
        if (!d.details || d.details.slots.join() !== "15,13,17,18" || d.dirty || !d.note.startsWith("Written"))
          return root.fail("applied " + d.note)
        root.phase++
        root.capture("written")
      } else if (root.phase === 12) {
        // stale view: the popup still shows A = F15; pretend it showed F14
        d.details = {profile: "Omarchy", slots: [14, 13, 17, 18]}
        d.clearDraft()
        d.preview(16)
        d.requestPlan()
        root.phase = 14
      } else if (root.phase === 14) {
        if (d.plan || d.note !== "Not written: changed since read.") return root.fail("stale " + d.note)
        root.phase++
        root.capture("refused")
      } else if (root.phase === 16) {
        d.run("keyboard")
        root.phase = 18
      } else if (root.phase === 18) {
        if (!d.details || d.details.slots.join() !== "15,13,17,18") return root.fail("reread")
        d.requestUndo()
        root.phase = 20
      } else if (root.phase === 20) {
        if (!d.plan || d.mode !== "undoplan" || d.plan.length !== 1 || d.plan[0].pair !== "6d:6a:69"
            || d.plan[0].packet !== "52 fa 03 0c 00 aa 09 71 6d 07 00 69") return root.fail("undo plan " + d.note)
        root.phase++
        root.capture("undo-plan")
      } else if (root.phase === 22) {
        d.confirmApply()
        root.phase = 24
      } else if (root.phase === 24) {
        if (!d.details || d.details.slots.join() !== "14,13,17,18" || !d.note.startsWith("Restored"))
          return root.fail("undone " + d.note)
        root.phase++
        root.capture("undone")
      } else if (root.phase === 26) {
        d.requestUndo()
        root.phase = 28
      } else if (root.phase === 28) {
        if (d.plan || d.note !== "Not written: nothing to undo.") return root.fail("second undo " + d.note)
        // unconfirmed results: acknowledgements are not confirmed values
        const kept = "/tmp/retro/popup-apply-abcdefgh"
        d.mode = "apply"
        d.finish(1, JSON.stringify({applied: false, uncertain: true, written: 1, backup: kept}))
        if (d.details || !d.note.startsWith("Unverified. 1 write(s) were acknowledged") || /landed|reports now/.test(d.note)
            || d.keptBackup !== kept) return root.fail("unverified " + d.note)
        d.resetRead()            // what a re-read does first
        if (d.note !== "" || d.keptBackup !== kept) return root.fail("backup lost on re-read")
        d.mode = "apply"
        d.finish(1, JSON.stringify({applied: false, written: 1, backup: kept, data: {profile: "Omarchy", slots: [14, 13, 17, 18]}}))
        if (!d.details || !d.note.startsWith("Not confirmed. 1 write(s) were acknowledged") || d.keptBackup !== kept)
          return root.fail("mismatch " + d.note)
        d.mode = "apply"
        d.finish(0, JSON.stringify({applied: true, written: 1, backup: kept, data: {slots: "bad"}}))
        if (d.details || !d.note.startsWith("Unverified") || d.keptBackup !== kept) return root.fail("success without state " + d.note)
        d.mode = "undo"
        d.finish(1, JSON.stringify({restored: false, uncertain: true, written: 0, backup: kept}))
        if (d.details || !d.note.startsWith("Unverified. 0 write(s)") || d.keptBackup !== kept) return root.fail("undo unverified " + d.note)
        // a backup path with spaces and non-ASCII characters is kept and shown
        const odd = "/home/u/My Backups/säilitus ü/popup-apply-abcdefgh"
        d.mode = "apply"
        d.finish(1, JSON.stringify({applied: false, uncertain: true, written: 1, backup: odd}))
        if (d.keptBackup !== odd) return root.fail("odd path dropped " + d.keptBackup)
        d.mode = "apply"
        d.finish(0, JSON.stringify({applied: true, written: 1, backup: odd, data: {profile: "Omarchy", slots: [14, 13, 17, 18]}}))
        if (d.note !== "Written and read back. Backup: " + odd || d.keptBackup !== "") return root.fail("odd path on success " + d.note)
        d.mode = "apply"
        d.finish(1, JSON.stringify({applied: false, uncertain: true, written: 1, backup: "/tmp/a\nb"}))
        if (d.keptBackup !== "location not reported") return root.fail("control character accepted")
        // no usable answer after a write was requested: never "Not written"
        for (const [code, raw] of [[-1, ""], [1, "Traceback"], [1, "{}"], [0, JSON.stringify({error: true, reason: "failed"})]]) {
          d.mode = "apply"
          d.finish(code, raw)
          if (d.details || !d.note.startsWith("Result unknown")) return root.fail("unknown result " + code + " " + d.note)
        }
        d.mode = "undo"
        d.finish(-1, "")
        if (!d.note.startsWith("Result unknown")) return root.fail("unknown undo " + d.note)
        d.mode = "apply"
        d.finish(1, JSON.stringify({error: true, reason: "changed since read"}))
        if (d.note !== "Not written: changed since read.") return root.fail("refusal " + d.note)
        // mouse: only changed fields gate Apply, and a blocked draft says why
        d.selectDevice("mouse")
        d.details = {version: "10.14", dpi: 1000, hz: 1000, lift: 1, slots: [-1, 16]}
        d.clearDraft()
        d.draftHz = 250
        if (!d.canApply || d.blocked !== "") return root.fail("rate-only change blocked")
        d.draftDpi = 800
        if (d.canApply || d.blocked !== "blockedDpi") return root.fail("custom dpi " + d.blocked)
        d.clearDraft()
        d.chosen = 0
        d.preview(15)
        if (d.canApply || d.blocked !== "blockedSide") return root.fail("side button " + d.blocked)
        d.clearDraft()
        d.chosen = 1
        d.preview(17)
        if (!d.canApply) return root.fail("rear change")
        d.plan = [{field: "rear", from: 16, to: 17, packet: "00 01 06 10 04 00 06 f5 00 00 00"}]
        d.mode = "plan"
        root.phase = 50
      } else if (root.phase === 50) {
        root.phase++
        root.capture("mouse-confirm")
      } else if (root.phase === 52) {
        d.selectDevice("keyboard")
        d.mode = "undo"
        d.finish(1, JSON.stringify({restored: false, uncertain: true, written: 0, backup: "/tmp/retro/popup-apply-abcdefgh"}))
        root.phase = 46
      } else if (root.phase === 46) {
        root.phase++
        root.capture("unverified")
      } else if (root.phase === 48) {
        d.selectDevice("mouse")
        if (d.canApply || d.keptBackup !== "") return root.fail("mouse apply")
        d.selectDevice("keyboard")
        d.details = {profile: "Omarchy", slots: [14, 13, 17, 18]}
        d.clearDraft()
        d.preview(15)
        d.planTokens = ["A:14:15"]
        d.mode = "plan"
        d.finish(1, '{"error":true,"reason":"device access denied"}')
        if (!d.accessDenied || d.details || d.planTokens.length || d.dirty || d.plan) return root.fail("stale denial")
        d.run("scan")
        root.phase = 42
      } else if (root.phase === 42) {
        d.finish(1, '{"reason":"device access denied"}')
        if (d.accessDenied || !d.failed || d.canApply) return root.fail("malformed refusal")
        view.active = false
        root.phase = 44
        view.active = true
      } else if (root.phase === 44) {
        if (d.failed || d.showHelp || d.accessDenied || d.details || d.connection !== "wired") return root.fail("reopen")
        // 2.4 GHz mouse: read through the receiver, never written.
        const radio = extra => JSON.stringify(Object.assign({keyboard: "wired", mouse: "receiver"}, extra))
        const shown = {version: "10.14", dpi: 1600, hz: 500, lift: 1, slots: [15, 16]}
        d.receive(radio({}))
        d.selectDevice("mouse")
        if (!d.radio || !d.readable || d.details || d.failed) return root.fail("radio scan")
        d.receive(radio({link: "linked", data: shown}))
        if (d.failed || !d.details || d.details.hz !== 500 || d.link !== "linked") return root.fail("radio read")
        d.preview(17)
        if (d.dirty || d.canApply) return root.fail("radio buttons")
        for (const hz of [8000, 123, 500]) {
          d.draftHz = hz
          if (d.canApply) return root.fail("radio rate " + hz)
        }
        d.draftDpi = 800
        d.draftHz = 1000
        if (d.canApply) return root.fail("radio dpi")
        d.draftDpi = 1600
        if (!d.canApply) return root.fail("radio rate")
        const wireless = "00 01 06 0d 04 05 02 00 00 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f 00 00"
        const cable = "00 01 06 0d 04 06 02 00 00 00 00 fa 00 f4 01 e8 03 d0 07 a0 0f 40 1f"
        if (d.mousePacket("hz", 1000) !== wireless || d.mousePacket("hz", 8000) !== ""
            || d.mousePacket("dpi", 800) !== "" || d.mousePacket("front", 17) !== "") return root.fail("radio packet")
        for (const packet of [cable, wireless]) {
          d.mode = "plan"
          d.planTokens = ["hz:500:1000"]
          d.receiveChange(0, JSON.stringify({plan: [{field: "hz", from: 500, to: 1000, packet: packet}]}))
          if ((d.plan !== null) !== (packet === wireless)) return root.fail("radio plan " + packet)
        }
        d.cancelPlan()
        d.mode = "read"
        d.receive(radio({link: "asleep"}))
        if (d.failed || d.details || d.link !== "asleep" || !d.readable) return root.fail("radio asleep")
        d.receive(radio({link: "off"}))
        if (d.failed || d.details || d.link !== "off") return root.fail("radio off")
        const bad = [radio({link: "asleep", data: shown}), radio({link: "linked"}), radio({data: shown}),
                     radio({link: "bogus"}), JSON.stringify({keyboard: "wired", mouse: "wired", link: "linked", data: shown})]
        for (const raw of bad) {
          d.receive(radio({}))
          d.receive(raw)
          if (!d.failed || d.details || d.link !== "") return root.fail("radio refusal " + raw)
        }
        console.log("RETRO_PASS")
        Qt.quit()
      }
    }
  }
}
