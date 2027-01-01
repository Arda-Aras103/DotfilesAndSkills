import QtQuick
import QtQuick.Layouts
import org.kde.plasma.components as PlasmaComponents3
import org.kde.plasma.plasma5support as Plasma5Support
import org.kde.kirigami as Kirigami

Item {
    id: root

    property bool active: false
    property string trackKey: ""
    property bool expanded: false

    property bool isLiked: false
    property bool isDisliked: false
    property int actionSeq: 0

    readonly property color colLike: "#9ece6a"
    readonly property color colDislike: "#f7768e"
    readonly property color colIdentify: "#7dcfff"
    readonly property string statusCmd: "\"$HOME/.local/bin/vesper\" status --json"

    visible: active && trackKey.length > 0
    implicitHeight: visible ? row.implicitHeight : 0
    implicitWidth: visible ? row.implicitWidth : 0
    Layout.preferredHeight: implicitHeight
    Layout.preferredWidth: implicitWidth

    onActiveChanged: {
        if (active) {
            refreshTimer.restart()
        } else {
            isLiked = false
            isDisliked = false
        }
    }

    onTrackKeyChanged: {
        if (active && trackKey.length > 0) {
            refreshTimer.restart()
        }
    }

    onExpandedChanged: {
        if (expanded && active) {
            refreshTimer.restart()
        }
    }

    Component.onCompleted: {
        if (active) {
            refreshTimer.restart()
        }
    }

    Timer {
        id: refreshTimer
        interval: 150
        repeat: false
        onTriggered: root.fetchStatus()
    }

    Plasma5Support.DataSource {
        id: execSource
        engine: "executable"
        connectedSources: []

        onNewData: function(sourceName, data) {
            if (sourceName === root.statusCmd) {
                var stdout = String(data["stdout"] || "").trim()
                if (stdout.length > 0) {
                    try {
                        var st = JSON.parse(stdout)
                        root.isLiked = Boolean(st.is_liked)
                        root.isDisliked = Boolean(st.is_disliked)
                    } catch (e) {}
                }
            } else {
                refreshTimer.restart()
            }
            disconnectSource(sourceName)
        }
    }

    function fetchStatus() {
        if (!root.active) return
        execSource.disconnectSource(root.statusCmd)
        execSource.connectSource(root.statusCmd)
    }

    function runAction(subcmd) {
        root.actionSeq += 1
        var cmd = "\"$HOME/.local/bin/vesper\" " + subcmd + " >/dev/null 2>&1 # " + root.actionSeq
        execSource.connectSource(cmd)
    }

    component RatingButton: Rectangle {
        id: btn
        property url iconSource
        property bool checked: false
        property color activeColor: Kirigami.Theme.highlightColor
        property string tooltipText: ""
        signal clicked()

        implicitWidth: 32
        implicitHeight: 28
        radius: 8
        color: {
            if (ma.pressed) return Qt.rgba(activeColor.r, activeColor.g, activeColor.b, 0.28)
            if (ma.containsMouse) return Qt.rgba(activeColor.r, activeColor.g, activeColor.b, 0.18)
            if (checked) return Qt.rgba(activeColor.r, activeColor.g, activeColor.b, 0.14)
            return "transparent"
        }

        Behavior on color {
            ColorAnimation { duration: 120 }
        }

        Kirigami.Icon {
            anchors.centerIn: parent
            width: 16
            height: 16
            source: btn.iconSource
            isMask: true
            color: (btn.checked || ma.containsMouse) ? btn.activeColor : Kirigami.Theme.textColor
            opacity: (btn.checked || ma.containsMouse) ? 1.0 : 0.8
        }

        MouseArea {
            id: ma
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: btn.clicked()
        }

        PlasmaComponents3.ToolTip.visible: ma.containsMouse && btn.tooltipText.length > 0
        PlasmaComponents3.ToolTip.delay: Kirigami.Units.toolTipDelay
        PlasmaComponents3.ToolTip.text: btn.tooltipText
    }

    RowLayout {
        id: row
        anchors.centerIn: parent
        spacing: 12

        RatingButton {
            iconSource: root.isDisliked
                ? Qt.resolvedUrl("icons/thumb-down-filled.svg")
                : Qt.resolvedUrl("icons/thumb-down.svg")
            checked: root.isDisliked
            activeColor: root.colDislike
            tooltipText: root.isDisliked ? "Remove dislike (Meta+Alt+D)" : "Dislike & skip (Meta+Alt+D)"
            onClicked: {
                root.isDisliked = !root.isDisliked
                if (root.isDisliked) root.isLiked = false
                root.runAction("dislike")
            }
        }

        RatingButton {
            iconSource: Qt.resolvedUrl("icons/audio-waveform.svg")
            activeColor: root.colIdentify
            tooltipText: "Identify track (Meta+Alt+S)"
            onClicked: root.runAction("identify")
        }

        RatingButton {
            iconSource: root.isLiked
                ? Qt.resolvedUrl("icons/thumb-up-filled.svg")
                : Qt.resolvedUrl("icons/thumb-up.svg")
            checked: root.isLiked
            activeColor: root.colLike
            tooltipText: root.isLiked ? "Remove like (Meta+Alt+L)" : "Like (Meta+Alt+L)"
            onClicked: {
                root.isLiked = !root.isLiked
                if (root.isLiked) root.isDisliked = false
                root.runAction("like")
            }
        }
    }
}
