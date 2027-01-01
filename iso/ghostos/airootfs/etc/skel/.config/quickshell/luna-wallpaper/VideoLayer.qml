import QtQuick
import QtMultimedia

// Optional: the shader remains underneath until a real video frame arrives.
Item {
    id: layer
    property url clip
    property bool hasFrame: false
    readonly property string status: player.playbackState + ":" + player.position
    opacity: hasFrame && player.playbackState === MediaPlayer.PlayingState ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: 420; easing.type: Easing.InOutCubic } }
    onClipChanged: hasFrame = false

    VideoOutput {
        id: output
        anchors.fill: parent
        fillMode: VideoOutput.PreserveAspectCrop
    }
    Connections {
        target: output.videoSink
        function onVideoFrameChanged() {
            if (player.playbackState === MediaPlayer.PlayingState)
                layer.hasFrame = true
        }
    }
    MediaPlayer {
        id: player
        source: layer.clip
        videoOutput: output
        loops: MediaPlayer.Infinite
        onSourceChanged: {
            if (source.toString() !== "")
                play()
            else
                stop()
        }
        onErrorOccurred: function(error, message) {
            layer.hasFrame = false
            stop()
        }
    }
}
