"""Keep the macOS application responsive while the local HTTP server runs."""

import threading


def serve_desktop(server, reopen):
    # Cocoa must own the main thread. Running serve_forever there prevents macOS
    # from delivering Dock/Finder reopen events and marks the app Not Responding.
    from AppKit import (
        NSAlert,
        NSApplication,
        NSApplicationActivationPolicyRegular,
        NSEvent,
        NSEventTypeApplicationDefined,
        NSMenu,
        NSMenuItem,
        NSTerminateCancel,
    )
    from Foundation import NSObject, NSTimer

    application = NSApplication.sharedApplication()
    application.setActivationPolicy_(NSApplicationActivationPolicyRegular)
    failures = []

    class FormLocalDelegate(NSObject):
        def applicationShouldHandleReopen_hasVisibleWindows_(self, sender, visible):
            self.openReview_(sender)
            return False

        def openReview_(self, sender):
            try:
                reopen()
            except (OSError, ValueError):
                alert = NSAlert.alloc().init()
                alert.setMessageText_("Could not open FormLocal in Chrome")
                alert.setInformativeText_("Check that Google Chrome is installed, then try again.")
                alert.runModal()

        def applicationShouldTerminate_(self, sender):
            # Complete an in-flight action before closing the backend. Never
            # close the browser containing the user's application or form.
            def shutdown():
                with server.workspace.lock:
                    server.shutdown()

            threading.Thread(target=shutdown, daemon=True).start()
            return NSTerminateCancel

        def checkServer_(self, timer):
            if not thread.is_alive():
                application.stop_(None)
                # stop: takes effect after the next event is processed.
                event = NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
                    NSEventTypeApplicationDefined, (0, 0), 0, 0, 0, None, 0, 0, 0
                )
                application.postEvent_atStart_(event, True)

    delegate = FormLocalDelegate.alloc().init()
    application.setDelegate_(delegate)
    menu = NSMenu.alloc().init()
    item = NSMenuItem.alloc().init()
    submenu = NSMenu.alloc().initWithTitle_("FormLocal")
    open_item = submenu.addItemWithTitle_action_keyEquivalent_("Open FormLocal", "openReview:", "o")
    open_item.setTarget_(delegate)
    submenu.addItem_(NSMenuItem.separatorItem())
    submenu.addItemWithTitle_action_keyEquivalent_("Quit FormLocal", "terminate:", "q")
    item.setSubmenu_(submenu)
    menu.addItem_(item)
    application.setMainMenu_(menu)

    def serve():
        try:
            server.serve_forever()
        except Exception as exc:
            failures.append(exc)

    thread = threading.Thread(target=serve, daemon=True)
    timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        0.2, delegate, "checkServer:", None, True
    )
    thread.start()
    try:
        application.run()
    finally:
        timer.invalidate()
        if thread.is_alive():
            server.shutdown()
        thread.join()
        application.setDelegate_(None)
    if failures:
        raise failures[0]
