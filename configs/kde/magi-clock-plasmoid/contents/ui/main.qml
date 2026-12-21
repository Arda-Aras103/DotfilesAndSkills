import QtQuick
import QtQuick.Layouts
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
        implicitWidth: 440
        implicitHeight: 190

        readonly property string timeStr: Qt.formatTime(root.now, root.showSeconds ? "HH:mm:ss" : "HH:mm")
        readonly property string dateStr: Qt.formatDate(root.now, "ddd  //  dd MMM yyyy").toUpperCase()
        readonly property int clockPx: Math.max(52, Math.min(78, width * 0.175))

        // Translucent NERV tactical HUD container
        Rectangle {
            id: hudCard
            anchors.fill: parent
            anchors.margins: 4
            color: "#940a0e16"
            border.width: 1
            border.color: "#44385173"
            radius: 3
            clip: true

            // Subtle official NERV emblem watermark in top-right
            Image {
                source: Qt.resolvedUrl("nerv-rei.svg")
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.rightMargin: 12
                width: 112
                height: 112
                fillMode: Image.PreserveAspectFit
                opacity: 0.14
                smooth: true
            }

            // Left crimson telemetry accent rail
            Rectangle {
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: 3
                color: "#e03e52"
            }

            // Tactical L-shaped corner brackets
            // Top-left
            Rectangle { x: 0; y: 0; width: 16; height: 2; color: "#e03e52" }
            Rectangle { x: 0; y: 0; width: 2; height: 16; color: "#e03e52" }
            // Top-right
            Rectangle { anchors.right: parent.right; y: 0; width: 16; height: 2; color: "#88c9f2" }
            Rectangle { anchors.right: parent.right; y: 0; width: 2; height: 16; color: "#88c9f2" }
            // Bottom-left
            Rectangle { x: 0; anchors.bottom: parent.bottom; width: 16; height: 2; color: "#88c9f2" }
            Rectangle { x: 0; anchors.bottom: parent.bottom; width: 2; height: 16; color: "#88c9f2" }
            // Bottom-right
            Rectangle { anchors.right: parent.right; anchors.bottom: parent.bottom; width: 16; height: 2; color: "#e03e52" }
            Rectangle { anchors.right: parent.right; anchors.bottom: parent.bottom; width: 2; height: 16; color: "#e03e52" }

            Column {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.leftMargin: 18
                anchors.rightMargin: 16
                spacing: 6

                // Top header bar with pulsing LED + EVA-00 badge
                Item {
                    width: parent.width
                    height: 18
                    Row {
                        anchors.left: parent.left
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 7
                        Rectangle {
                            id: pulseDot
                            width: 7
                            height: 7
                            radius: 1
                            anchors.verticalCenter: parent.verticalCenter
                            color: "#e03e52"
                            SequentialAnimation on opacity {
                                loops: Animation.Infinite
                                NumberAnimation { to: 0.25; duration: 950; easing.type: Easing.InOutSine }
                                NumberAnimation { to: 1.0; duration: 950; easing.type: Easing.InOutSine }
                            }
                        }
                        Text {
                            text: "TOKYO-3 // MAGI-01"
                            color: "#e03e52"
                            font.family: "JetBrainsMono Nerd Font"
                            font.pixelSize: 11
                            font.weight: Font.Bold
                            font.letterSpacing: 2.0
                        }
                    }
                    Rectangle {
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        width: badgeText.implicitWidth + 12
                        height: 16
                        radius: 2
                        color: "#2288c9f2"
                        border.width: 1
                        border.color: "#88c9f2"
                        Text {
                            id: badgeText
                            anchors.centerIn: parent
                            text: "UNIT-00"
                            color: "#a6dcff"
                            font.family: "JetBrainsMono Nerd Font"
                            font.pixelSize: 9
                            font.weight: Font.Bold
                            font.letterSpacing: 1.4
                        }
                    }
                }

                // Crisp monospace clock
                Text {
                    text: timeStr
                    color: "#e6edf7"
                    style: Text.Outline
                    styleColor: "#cc0a0e16"
                    font.family: "JetBrainsMono Nerd Font"
                    font.pixelSize: clockPx
                    font.weight: Font.Bold
                    font.letterSpacing: 4
                }

                // Dual-tone divider bar
                Row {
                    width: parent.width
                    spacing: 4
                    Rectangle { width: 48; height: 2; color: "#e03e52" }
                    Rectangle { width: Math.max(80, parent.width - 52); height: 2; color: "#88c9f2"; opacity: 0.65 }
                }

                // Date + micro motto footer
                Item {
                    width: parent.width
                    height: 18
                    Text {
                        anchors.left: parent.left
                        anchors.verticalCenter: parent.verticalCenter
                        text: dateStr
                        color: "#88c9f2"
                        font.family: "JetBrainsMono Nerd Font"
                        font.pixelSize: 12
                        font.weight: Font.DemiBold
                        font.letterSpacing: 2.0
                    }
                    Text {
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        text: "FIRST CHILD"
                        color: "#637794"
                        font.family: "JetBrainsMono Nerd Font"
                        font.pixelSize: 9
                        font.weight: Font.Bold
                        font.letterSpacing: 1.8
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
