import QtQuick

Item {
    id: frame
    property string requestedPath: ""
    property string videoDirectory: ""
    readonly property var films: ({
        "luna-drift": "lost-dimension",
        "faithful-witness": "silent-abyss",
        "lesser-light": "event-horizon",
        "moonlit-refuge": "phantom-valley",
        "night-of-praise": "fractured-reality",
        "eternal-light": "celestial-sanctuary"
    })
    readonly property string videoState: movie.item ? movie.item.status : ""
    property string themeKey: ""
    property int styleIndex: -1
    property real phase: 0
    property real reveal: 1
    property real effect: 0
    signal ready(string path)
    signal failed(string path)
    readonly property var themes: ["luna-drift", "faithful-witness", "lesser-light",
        "moonlit-refuge", "night-of-praise", "eternal-light"]
    function load(path) {
        artwork.source = ""
        requestedPath = path
        // Only map known theme defaults; arbitrary custom wallpapers remain untouched.
        const filename = path.substring(path.lastIndexOf("/") + 1)
        const name = filename.replace(/\.(png|jpe?g|webp)$/i, "")
        styleIndex = path.includes("/concepts/") ? themes.indexOf(name) : -1
        themeKey = styleIndex >= 0 ? name : ""
        artwork.source = themeKey ? Qt.resolvedUrl("scenes/" + themeKey + ".jpg")
                                 : "file://" + path
    }
    function clear() {
        artwork.source = ""
        requestedPath = ""
        themeKey = ""
        styleIndex = -1
    }
    Image {
        id: artwork
        visible: false
        asynchronous: true
        cache: false
        smooth: true
        onStatusChanged: {
            if (status === Image.Ready && frame.requestedPath)
                frame.ready(frame.requestedPath)
            else if (status === Image.Error && frame.requestedPath) {
                if (frame.themeKey) {
                    // Preserve the previous verse-bearing wallpaper if a new asset is unavailable.
                    frame.themeKey = ""
                    frame.styleIndex = -1
                    source = "file://" + frame.requestedPath
                } else frame.failed(frame.requestedPath)
            }
        }
    }
    // Use the same two slots as the image transition. No third player is
    // created on repeated shortcuts; unloading a slot also stops its decoder.
    Loader {
        id: movie
        anchors.fill: parent
        z: 1
        active: frame.visible && frame.themeKey !== "" && frame.videoDirectory !== ""
        source: "VideoLayer.qml"
        opacity: frame.reveal
        onLoaded: item.clip = frame.videoDirectory + frame.films[frame.themeKey] + ".mp4"
    }
    ShaderEffect {
        anchors.fill: parent
        visible: artwork.status === Image.Ready
        property var source: artwork
        property real phase: frame.phase
        property real style: frame.styleIndex
        property real reveal: frame.reveal
        property real effect: frame.effect
        property vector2d crop: {
            const aspect = width / Math.max(1, height)
            const imageAspect = artwork.sourceSize.width / Math.max(1, artwork.sourceSize.height)
            return Qt.vector2d(Math.min(1, aspect/imageAspect), Math.min(1,imageAspect/aspect))
        }
        fragmentShader: Qt.resolvedUrl("ambient.frag.qsb")
    }
}
