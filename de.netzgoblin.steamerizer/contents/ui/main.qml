import QtQuick
import QtQuick.Layouts
import QtWebEngine
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PC
import org.kde.plasma.configuration as Config

PlasmoidItem {
    id: root

    // Set your local URL here
    property string targetUrl: "http://localhost:1337"

    // Automatically show the webpage directly when placed on the desktop
    preferredRepresentation: Plasmoid.formFactor === PlasmaCore.Types.Planar 
                             ? root.fullRepresentation 
                             : root.compactRepresentation

    // Icon shown if placed inside a panel
    compactRepresentation: PC.ToolButton {
        icon.name: Plasmoid.icon
        onClicked: root.expanded = !root.expanded
    }

    // The embedded browser view
    fullRepresentation: Item {
        Layout.minimumWidth: 850
        Layout.minimumHeight: 700
        Layout.preferredWidth: 850
        Layout.preferredHeight: 700

        WebEngineView {
            id: webView
            anchors.fill: parent
            url: root.targetUrl

            // Hide the view together with the popup, otherwise it stays black
            // when the popup is reopened. On the desktop there is no popup.
            visible: root.expanded || Plasmoid.formFactor === PlasmaCore.Types.Planar

            // Links that open a new tab (Achievements) go to the default browser.
            // Without this handler the web view ignores them.
            onNewWindowRequested: request => Qt.openUrlExternally(request.requestedUrl)
        }
    }
}
