import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.ksysguard.sensors as Sensors

PlasmoidItem {
    id: root

    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    preferredRepresentation: fullRepresentation

    Sensors.Sensor {
        id: cpuSensor
        sensorId: "cpu/all/usage"
        updateRateLimit: 1500
    }

    Sensors.Sensor {
        id: memSensor
        sensorId: "memory/physical/usedPercent"
        updateRateLimit: 2000
    }

    Sensors.Sensor {
        id: tempSensor
        sensorId: "cpu/all/averageTemperature"
        updateRateLimit: 2000
    }

    function clampPct(v) {
        if (isNaN(v) || v === undefined || v === null) return 0;
        return Math.max(0, Math.min(100, Number(v)));
    }

    fullRepresentation: Item {
        implicitWidth: 360
        implicitHeight: 190

        readonly property real cpuVal: root.clampPct(cpuSensor.value)
        readonly property real memVal: root.clampPct(memSensor.value)
        readonly property real tempVal: root.clampPct(tempSensor.value)
        readonly property real syncRatio: Math.max(0, Math.min(100, 100.0 - (cpuVal * 0.5 + memVal * 0.5) * 0.4))
        readonly property bool isAlert: (cpuVal >= 85 || tempVal >= 82)

        Rectangle {
            id: hudCard
            anchors.fill: parent
            anchors.margins: 4
            color: "#940a0e16"
            border.width: 1
            border.color: isAlert ? "#aae03e52" : "#44385173"
            radius: 3
            clip: true

            // Right crimson telemetry rail
            Rectangle {
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: 3
                color: isAlert ? "#e03e52" : "#88c9f2"
            }

            // Tactical L-shaped corner brackets
            Rectangle { x: 0; y: 0; width: 16; height: 2; color: "#88c9f2" }
            Rectangle { x: 0; y: 0; width: 2; height: 16; color: "#88c9f2" }
            Rectangle { anchors.right: parent.right; y: 0; width: 16; height: 2; color: "#e03e52" }
            Rectangle { anchors.right: parent.right; y: 0; width: 2; height: 16; color: "#e03e52" }
            Rectangle { x: 0; anchors.bottom: parent.bottom; width: 16; height: 2; color: "#e03e52" }
            Rectangle { x: 0; anchors.bottom: parent.bottom; width: 2; height: 16; color: "#e03e52" }
            Rectangle { anchors.right: parent.right; anchors.bottom: parent.bottom; width: 16; height: 2; color: "#88c9f2" }
            Rectangle { anchors.right: parent.right; anchors.bottom: parent.bottom; width: 2; height: 16; color: "#88c9f2" }

            Column {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                anchors.leftMargin: 16
                anchors.rightMargin: 18
                spacing: 10

                // Header with status pill
                Item {
                    width: parent.width
                    height: 18
                    Rectangle {
                        anchors.left: parent.left
                        anchors.verticalCenter: parent.verticalCenter
                        width: statusTxt.implicitWidth + 12
                        height: 16
                        radius: 2
                        color: isAlert ? "#33e03e52" : "#226fd6c8"
                        border.width: 1
                        border.color: isAlert ? "#e03e52" : "#6fd6c8"
                        Text {
                            id: statusTxt
                            anchors.centerIn: parent
                            text: isAlert ? "ALERT" : "NORMAL"
                            color: isAlert ? "#f26b7d" : "#6fd6c8"
                            font.family: "JetBrainsMono Nerd Font"
                            font.pixelSize: 9
                            font.weight: Font.Bold
                            font.letterSpacing: 1.4
                        }
                    }
                    Row {
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 7
                        Text {
                            text: "MAGI // TELEMETRY"
                            color: "#e03e52"
                            font.family: "JetBrainsMono Nerd Font"
                            font.pixelSize: 11
                            font.weight: Font.Bold
                            font.letterSpacing: 1.8
                        }
                        Rectangle {
                            width: 7
                            height: 7
                            radius: 1
                            anchors.verticalCenter: parent.verticalCenter
                            color: "#e03e52"
                        }
                    }
                }

                // 01 MELCHIOR // CPU
                Column {
                    width: parent.width
                    spacing: 4
                    Item {
                        width: parent.width
                        height: 15
                        Text {
                            anchors.left: parent.left
                            text: "01 MELCHIOR  // CPU"
                            color: "#b6c7de"
                            font.family: "JetBrainsMono Nerd Font"
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.3
                        }
                        Text {
                            anchors.right: parent.right
                            text: Math.round(cpuVal) + "%"
                            color: cpuVal >= 80 ? "#e03e52" : (cpuVal >= 70 ? "#f0b35c" : "#e6edf7")
                            font.family: "JetBrainsMono Nerd Font"
                            font.pixelSize: 12
                            font.weight: Font.Bold
                        }
                    }
                    Rectangle {
                        width: parent.width
                        height: 6
                        radius: 1
                        color: "#151c2c"
                        border.width: 1
                        border.color: "#26354d"
                        Rectangle {
                            width: Math.max(3, parent.width * (cpuVal / 100.0))
                            height: parent.height
                            radius: 1
                            color: cpuVal >= 80 ? "#e03e52" : (cpuVal >= 70 ? "#f0b35c" : "#88c9f2")
                            Behavior on width { NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
                        }
                    }
                }

                // 02 BALTHASAR // MEM
                Column {
                    width: parent.width
                    spacing: 4
                    Item {
                        width: parent.width
                        height: 15
                        Text {
                            anchors.left: parent.left
                            text: "02 BALTHASAR // MEM"
                            color: "#b6c7de"
                            font.family: "JetBrainsMono Nerd Font"
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.3
                        }
                        Text {
                            anchors.right: parent.right
                            text: Math.round(memVal) + "%"
                            color: memVal >= 85 ? "#e03e52" : (memVal >= 70 ? "#f0b35c" : "#e6edf7")
                            font.family: "JetBrainsMono Nerd Font"
                            font.pixelSize: 12
                            font.weight: Font.Bold
                        }
                    }
                    Rectangle {
                        width: parent.width
                        height: 6
                        radius: 1
                        color: "#151c2c"
                        border.width: 1
                        border.color: "#26354d"
                        Rectangle {
                            width: Math.max(3, parent.width * (memVal / 100.0))
                            height: parent.height
                            radius: 1
                            color: memVal >= 85 ? "#e03e52" : (memVal >= 70 ? "#f0b35c" : "#6fd6c8")
                            Behavior on width { NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
                        }
                    }
                }

                // 03 CASPER // TMP
                Column {
                    width: parent.width
                    spacing: 4
                    Item {
                        width: parent.width
                        height: 15
                        Text {
                            anchors.left: parent.left
                            text: "03 CASPER    // TMP"
                            color: "#b6c7de"
                            font.family: "JetBrainsMono Nerd Font"
                            font.pixelSize: 10
                            font.weight: Font.DemiBold
                            font.letterSpacing: 1.3
                        }
                        Text {
                            anchors.right: parent.right
                            text: tempVal > 0 ? (Math.round(tempVal) + "°C") : "--°C"
                            color: tempVal >= 80 ? "#e03e52" : (tempVal >= 65 ? "#f0b35c" : "#a6dcff")
                            font.family: "JetBrainsMono Nerd Font"
                            font.pixelSize: 12
                            font.weight: Font.Bold
                        }
                    }
                    Rectangle {
                        width: parent.width
                        height: 6
                        radius: 1
                        color: "#151c2c"
                        border.width: 1
                        border.color: "#26354d"
                        Rectangle {
                            width: Math.max(3, parent.width * (tempVal / 100.0))
                            height: parent.height
                            radius: 1
                            color: tempVal >= 80 ? "#e03e52" : (tempVal >= 65 ? "#f0b35c" : "#a6dcff")
                            Behavior on width { NumberAnimation { duration: 250; easing.type: Easing.OutCubic } }
                        }
                    }
                }

                // Micro footer
                Item {
                    width: parent.width
                    height: 12
                    Text {
                        anchors.left: parent.left
                        text: "SYNC RATIO :: " + syncRatio.toFixed(1) + "%"
                        color: "#637794"
                        font.family: "JetBrainsMono Nerd Font"
                        font.pixelSize: 9
                        font.weight: Font.Bold
                        font.letterSpacing: 1.5
                    }
                    Text {
                        anchors.right: parent.right
                        text: "NERV-HQ"
                        color: "#637794"
                        font.family: "JetBrainsMono Nerd Font"
                        font.pixelSize: 9
                        font.weight: Font.Bold
                        font.letterSpacing: 1.5
                    }
                }
            }
        }
    }
}
