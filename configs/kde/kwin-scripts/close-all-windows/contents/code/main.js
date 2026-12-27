function isCloseableAppWindow(window) {
    if (!window || !window.closeable) {
        return false;
    }
    if (!window.normalWindow && !window.dialog) {
        return false;
    }
    if (window.specialWindow || window.desktopWindow || window.dock) {
        return false;
    }
    if (window.activities && window.activities.length > 0 && !window.activities.includes(workspace.currentActivity)) {
        return false;
    }
    return true;
}

function closeWindows(windows) {
    for (const window of windows) {
        try {
            if (window && window.closeable) {
                window.closeWindow();
            }
        } catch (e) {
            // Ignore windows already destroyed as children of a previously closed window.
        }
    }
}

function closeAllWindows() {
    closeWindows(workspace.windowList().filter(isCloseableAppWindow));
}

function closeCurrentDesktopWindows() {
    closeWindows(
        workspace.windowList().filter(window =>
            isCloseableAppWindow(window) &&
            (!window.desktops.length || window.desktops.includes(workspace.currentDesktopForScreen(window.output)))
        )
    );
}

registerShortcut(
    "CloseAllWindows",
    "Close all windows across all desktops",
    "Meta+Ctrl+Shift+Q",
    closeAllWindows
);

registerShortcut(
    "CloseCurrentDesktopWindows",
    "Close all windows on current desktop",
    "Meta+Shift+Q",
    closeCurrentDesktopWindows
);
