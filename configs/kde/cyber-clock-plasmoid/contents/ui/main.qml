import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore

PlasmoidItem {
    id: root

    property date now: new Date()
    property bool showSeconds: false

    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    preferredRepresentation: fullRepresentation

    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: root.now = new Date()
    }

    fullRepresentation: Item {
        implicitWidth: 680
        implicitHeight: 220

        readonly property string timeStr: Qt.formatTime(root.now, root.showSeconds ? "HH:mm:ss" : "HH:mm")
        readonly property string dayStr: Qt.formatDate(root.now, "dddd").toUpperCase()
        readonly property string calStr: Qt.formatDate(root.now, "dd MMM yyyy").toUpperCase()
        readonly property int clockPx: Math.max(76, Math.min(128, width * 0.19))

        // Crisp foreground typography with pixel-locked per-item drop shadows
        Column {
            anchors.centerIn: parent
            spacing: 8

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: timeStr
                color: "#c0caf5"
                style: Text.Outline
                styleColor: "#b316161e"
                font.family: "JetBrainsMono Nerd Font"
                font.pixelSize: clockPx
                font.weight: Font.Black
                font.letterSpacing: 5

                Text {
                    z: -1
                    x: 3
                    y: 4
                    text: parent.text
                    font: parent.font
                    color: "#16161e"
                    opacity: 0.65
                }
            }

            Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter
                width: Math.min(360, parent.parent.width * 0.58)
                height: 2
                Kirigami.Theme.inherit: false
                Kirigami.Theme.colorSet: Kirigami.Theme.View
                color: Kirigami.Theme.focusColor
                opacity: 0.92
                Behavior on color { ColorAnimation { duration: 200 } }

                Rectangle {
                    z: -1
                    x: 1
                    y: 2
                    width: parent.width
                    height: parent.height
                    color: "#16161e"
                    opacity: 0.62
                }
            }

            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 12
                opacity: 0.96

                Text {
                    text: dayStr
                    color: "#a9b1d6"
                    style: Text.Outline
                    styleColor: "#cc16161e"
                    font.family: "JetBrainsMono Nerd Font"
                    font.pixelSize: 16
                    font.weight: Font.Bold
                    font.letterSpacing: 3

                    Text {
                        z: -1
                        x: 1
                        y: 2
                        text: parent.text
                        font: parent.font
                        color: "#16161e"
                        opacity: 0.62
                    }
                }

                Text {
                    text: "//"
                    Kirigami.Theme.inherit: false
                    Kirigami.Theme.colorSet: Kirigami.Theme.View
                    color: Kirigami.Theme.focusColor
                    style: Text.Outline
                    styleColor: "#cc16161e"
                    font.family: "JetBrainsMono Nerd Font"
                    font.pixelSize: 16
                    font.weight: Font.Black
                    font.letterSpacing: 2
                    Behavior on color { ColorAnimation { duration: 200 } }

                    Text {
                        z: -1
                        x: 1
                        y: 2
                        text: parent.text
                        font: parent.font
                        color: "#16161e"
                        opacity: 0.62
                    }
                }

                Text {
                    text: calStr
                    color: "#a9b1d6"
                    style: Text.Outline
                    styleColor: "#cc16161e"
                    font.family: "JetBrainsMono Nerd Font"
                    font.pixelSize: 16
                    font.weight: Font.Bold
                    font.letterSpacing: 3

                    Text {
                        z: -1
                        x: 1
                        y: 2
                        text: parent.text
                        font: parent.font
                        color: "#16161e"
                        opacity: 0.62
                    }
                }
            }
        }

        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: root.showSeconds = !root.showSeconds
        }
    }
}
