import QtQuick
import Quickshell
import qs.Commons as C

ShellRoot {
  id: root
  property int phase: 0
  property string out: Quickshell.env("RETRO_OUTPUT")
  FloatingWindow {
    implicitWidth: 500
    implicitHeight: 700
    color: C.Color.background
    Rectangle {
      id: frame
      color: C.Color.popups.background
      border.color: C.Color.accent
      width: 440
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
      console.log("SAVED", name, frame.width, frame.height)
      root.phase++
    })
  }
  Timer {
    interval: 450
    repeat: true
    running: true
    onTriggered: {
      const d = view.item
      if (!d || d.busy || root.phase % 2) return
      console.log("STEP", root.phase, d.failed, d.connection, d.implicitHeight)
      if (root.phase === 0) {
        if (d.connection !== "wired" || d.links.mouse !== "receiver" || d.details) throw Error("scan")
        d.run("keyboard")
        root.phase = 2
      } else if (root.phase === 2) {
        if (!d.details || d.details.slots.join() !== "14,13,17,18" || d.dirty) throw Error("read")
        d.chosen = 2
        d.preview(13)
        if (!d.conflict) throw Error("collision")
        d.preview(20)
        if (!d.dirty || d.conflict || d.details.slots[2] !== 17) throw Error("preview")
        root.phase = 4
      } else if (root.phase === 4) {
        root.phase++
        root.capture("keyboard")
      } else if (root.phase === 6) {
        d.clearDraft()
        if (d.dirty || d.draft[2] !== 17) throw Error("discard")
        d.selectDevice("mouse")
        // The mouse receiver is readable since 2026-12-24; this smoke does not read it.
        if (d.busy || d.details || d.connection !== "receiver" || !d.radio || !d.readable) throw Error("receiver")
        root.phase = 8
      } else if (root.phase === 8) {
        root.phase++
        root.capture("receiver")
      } else if (root.phase === 10) {
        d.receive(Quickshell.env("RETRO_REPLAY"))
        if (!d.details || d.details.slots.join() !== "15,16") throw Error("replay")
        d.preview(19)
        root.phase = 12
      } else if (root.phase === 12) {
        root.phase++
        root.capture("mouse-replay")
      } else if (root.phase === 14) {
        d.selectDevice("keyboard")
        d.receive(JSON.stringify({keyboard:"wired",mouse:"receiver",data:{profile:"<img>",slots:[14,13,17,18]}}))
        if (!d.failed || d.details || d.draft.length) throw Error("unsafe text")
        console.log("RETRO_PASS")
        Qt.quit()
      }
    }
  }
}
