import QtQuick
import qs.Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "spaghetticodez.8bitdo-retro"
  implicitWidth: trigger.implicitWidth
  implicitHeight: trigger.implicitHeight
  property bool popupOpen: false
  function close() { popupOpen = false }

  WidgetButton {
    id: trigger
    anchors.fill: parent
    bar: root.bar
    text: "󰌌"
    tooltipText: "8BitDo Retro"
    onPressed: function(button) {
      if (button === Qt.LeftButton) root.popupOpen = !root.popupOpen
    }
  }
  PopupCard {
    id: popup
    owner: root
    bar: root.bar
    anchorItem: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(440))
    contentHeight: popup.fittedContentHeight(body.active ? body.height : Style.space(180))
    Flickable {
      anchors.fill: parent
      clip: true
      contentWidth: width
      contentHeight: body.height
      boundsBehavior: Flickable.StopAtBounds
      Loader {
        id: body
        width: parent.width
        // Stay loaded while a helper runs, so closing the popup never kills a write.
        active: root.popupOpen || (body.item !== null && body.item.busy === true)
        source: "Deck.qml"
      }
    }
  }
}
