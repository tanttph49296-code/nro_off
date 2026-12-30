import argparse
import os
import re
import shutil
import struct
import subprocess
import tempfile


def replace_once(content: str, target: str, replacement: str, label: str) -> str:
    """Replace target exactly once, failing fast if missing or ambiguous."""
    count = content.count(target)
    if count != 1:
        raise RuntimeError(f"Expected 1 occurrence of '{label}', found {count}")
    return content.replace(target, replacement, 1)


def replace_at_least_once(content: str, target: str, replacement: str, label: str) -> str:
    """Replace all occurrences of target, failing fast if none found."""
    count = content.count(target)
    if count < 1:
        raise RuntimeError(f"Expected >= 1 occurrence of '{label}', found 0")
    return content.replace(target, replacement)


def patch_pbxproj(pbxproj_path: str, bundle_id: str) -> None:
    """Patch Xcode project settings and bundle NgocRongOffline.jar."""
    with open(pbxproj_path, "r", encoding="utf-8") as f:
        content = f.read()

    content = replace_at_least_once(
        content,
        "Resources/jars/minijvm_rt.jar,",
        "Resources/jars/minijvm_rt.jar,\n\t\t\t\tResources/jars/NgocRongOffline.jar,",
        "Resources/jars/minijvm_rt.jar,",
    )
    content = replace_at_least_once(
        content,
        "PRODUCT_NAME = JarBox;",
        "PRODUCT_NAME = NgocRongOffline;",
        "PRODUCT_NAME = JarBox;",
    )
    content = replace_at_least_once(
        content,
        'PRODUCT_BUNDLE_IDENTIFIER = "appstore.wp.ifresh.jar-box.app";',
        f'PRODUCT_BUNDLE_IDENTIFIER = "{bundle_id}";',
        "PRODUCT_BUNDLE_IDENTIFIER",
    )
    content = replace_at_least_once(
        content,
        "IPHONEOS_DEPLOYMENT_TARGET = 18.0;",
        "IPHONEOS_DEPLOYMENT_TARGET = 15.0;",
        "IPHONEOS_DEPLOYMENT_TARGET = 18.0;",
    )
    content = content.replace(
        "IPHONEOS_DEPLOYMENT_TARGET = 26.2;",
        "IPHONEOS_DEPLOYMENT_TARGET = 15.0;",
    )
    content, team_removed = re.subn(r"^[ \t]*DEVELOPMENT_TEAM = .*?;\r?\n", "", content, flags=re.MULTILINE)
    if team_removed < 1:
        raise RuntimeError("Expected at least 1 DEVELOPMENT_TEAM line in project.pbxproj")

    with open(pbxproj_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def patch_info_plist(plist_path: str, app_name: str) -> None:
    """Ensure CFBundleDisplayName is set in Info.plist."""
    with open(plist_path, "r", encoding="utf-8") as f:
        content = f.read()

    if "<key>CFBundleDisplayName</key>" not in content:
        content = replace_once(
            content,
            '<plist version="1.0">\n<dict>\n',
            f'<plist version="1.0">\n<dict>\n\t<key>CFBundleDisplayName</key>\n\t<string>{app_name}</string>\n',
            "Info.plist root <dict>",
        )

    with open(plist_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def patch_apps_list_vc(swift_path: str, default_width: int, default_height: int) -> None:
    """Patch AppsListViewController.swift for bundled game auto-install, HD presets, and iOS 15+ compat."""
    with open(swift_path, "r", encoding="utf-8") as f:
        content = f.read()

    content = replace_once(
        content,
        "    private var lastLayoutWidth: CGFloat = 0",
        "    private var lastLayoutWidth: CGFloat = 0\n    private var didAutoLaunch = false",
        "lastLayoutWidth property",
    )

    content = replace_once(
        content,
        """        // Ensure games directory exists
        try? FileManager.default.createDirectory(atPath: Self.gamesDirectory,
                                                  withIntermediateDirectories: true)
        scanApps()""",
        """        // Ensure games directory exists
        try? FileManager.default.createDirectory(atPath: Self.gamesDirectory,
                                                  withIntermediateDirectories: true)
        installBundledGamesIfNeeded()
        scanApps()""",
        "viewDidLoad scanApps()",
    )

    bundled_helper = """    private func installBundledGamesIfNeeded() {
        let fm = FileManager.default
        let bundledPath = Bundle.main.path(forResource: "NgocRongOffline", ofType: "jar")
            ?? Bundle.main.resourcePath.map { $0 + "/NgocRongOffline.jar" }
        guard let srcPath = bundledPath, fm.fileExists(atPath: srcPath) else {
            return
        }
        let destPath = Self.gamesDirectory + "/NgocRongOffline.jar"
        let srcSize = (try? fm.attributesOfItem(atPath: srcPath)[.size] as? NSNumber)?.int64Value ?? -1
        let dstSize = (try? fm.attributesOfItem(atPath: destPath)[.size] as? NSNumber)?.int64Value ?? -2
        if !fm.fileExists(atPath: destPath) || (srcSize > 0 && srcSize != dstSize) {
            try? fm.removeItem(atPath: destPath)
            try? fm.copyItem(atPath: srcPath, toPath: destPath)
        }
    }

    override func viewDidAppear(_ animated: Bool) {"""

    content = replace_once(
        content,
        "    override func viewDidAppear(_ animated: Bool) {",
        bundled_helper,
        "viewDidAppear anchor",
    )

    content = replace_once(
        content,
        """            DispatchQueue.main.async { [weak self] in
                guard let self else { return }
                self.apps = scannedApps
                self.springboardCollectionView.reloadData()
                self.emptyStateLabel.isHidden = !scannedApps.isEmpty
                print("[Swift] Found \\(scannedApps.count) MIDlet JARs in \\(gamesDir)")
            }""",
        """            DispatchQueue.main.async { [weak self] in
                guard let self else { return }
                self.apps = scannedApps
                self.springboardCollectionView.reloadData()
                self.emptyStateLabel.isHidden = !scannedApps.isEmpty
                print("[Swift] Found \\(scannedApps.count) MIDlet JARs in \\(gamesDir)")
                if !self.didAutoLaunch,
                   let idx = scannedApps.firstIndex(where: { $0.fileName.lowercased().contains("ngocrong") }) {
                    self.didAutoLaunch = true
                    self.launchApp(at: idx, animated: false)
                }
            }""",
        "scanApps main async block",
    )

    content = replace_once(
        content,
        '        ("480×800",  480, 800),',
        """        ("480×800",  480, 800),
        ("800×480",  800, 480),
        ("960×540",  960, 540),
        ("1024×600", 1024, 600),
        ("1280×720", 1280, 720),""",
        "resolutionOptions 480x800",
    )

    content = replace_once(
        content,
        """    static func resolution(for app: AppInfo) -> (w: Int, h: Int) {
        let gid = gameId(for: app)
        let w = UserDefaults.standard.object(forKey: "resW_\\(gid)") as? Int ?? 240
        let h = UserDefaults.standard.object(forKey: "resH_\\(gid)") as? Int ?? 320
        return (w, h)
    }""",
        f"""    static func resolution(for app: AppInfo) -> (w: Int, h: Int) {{
        let gid = gameId(for: app)
        let isNro = app.fileName.lowercased().contains("ngocrong")
        let defaultW = isNro ? {default_width} : 240
        let defaultH = isNro ? {default_height} : 320
        let w = UserDefaults.standard.object(forKey: "resW_\\(gid)") as? Int ?? defaultW
        let h = UserDefaults.standard.object(forKey: "resH_\\(gid)") as? Int ?? defaultH
        return (w, h)
    }}""",
        "resolution(for app:)",
    )

    old_did_select = """    func collectionView(_ collectionView: UICollectionView,
                        didSelectItemAt indexPath: IndexPath) {
        let app = apps[indexPath.item]

        let render3dScale = Self.is3DSupersampling(for: app) ? 3 : 1
        let res = Self.resolution(for: app)
        let fps = Self.fpsLimit(for: app)
        let gameVC = GameViewController(jarPath: app.path, appName: app.name, appIcon: app.icon,
                                         canvasWidth: res.w, canvasHeight: res.h,
                                         render3dScale: render3dScale, fpsLimit: fps)
        gameVC.modalPresentationStyle = .fullScreen

        let itemIndex = indexPath.item
        let options = UIViewController.Transition.ZoomOptions()
        options.interactiveDismissShouldBegin = { _ in false }
        // Zoom lands on the placeholder icon centered in the game screen
        options.alignmentRectProvider = { context in
            guard let gvc = context.zoomedViewController as? GameViewController,
                  let placeholder = gvc.placeholderIconView else {
                return .null
            }
            return placeholder.frame
        }

        gameVC.preferredTransition = .zoom(options: options) {
            [weak self] _ in
            guard let self,
                  let cell = self.springboardCollectionView.cellForItem(
                      at: IndexPath(item: itemIndex, section: 0)) as? SpringboardCell else {
                return nil
            }
            return cell.iconView
        }

        present(gameVC, animated: true)
    }"""

    new_did_select = """    func collectionView(_ collectionView: UICollectionView,
                        didSelectItemAt indexPath: IndexPath) {
        launchApp(at: indexPath.item, animated: true)
    }

    private func launchApp(at itemIndex: Int, animated: Bool) {
        guard itemIndex >= 0, itemIndex < apps.count else { return }
        let app = apps[itemIndex]

        let render3dScale = Self.is3DSupersampling(for: app) ? 3 : 1
        let res = Self.resolution(for: app)
        let fps = Self.fpsLimit(for: app)
        let gameVC = GameViewController(jarPath: app.path, appName: app.name, appIcon: app.icon,
                                         canvasWidth: res.w, canvasHeight: res.h,
                                         render3dScale: render3dScale, fpsLimit: fps)
        gameVC.modalPresentationStyle = .fullScreen

        if animated, #available(iOS 18.0, *) {
            let options = UIViewController.Transition.ZoomOptions()
            options.interactiveDismissShouldBegin = { _ in false }
            // Zoom lands on the placeholder icon centered in the game screen
            options.alignmentRectProvider = { context in
                guard let gvc = context.zoomedViewController as? GameViewController,
                      let placeholder = gvc.placeholderIconView else {
                    return .null
                }
                return placeholder.frame
            }

            gameVC.preferredTransition = .zoom(options: options) {
                [weak self] _ in
                guard let self,
                      let cell = self.springboardCollectionView.cellForItem(
                          at: IndexPath(item: itemIndex, section: 0)) as? SpringboardCell else {
                    return nil
                }
                return cell.iconView
            }
        }

        present(gameVC, animated: animated)
    }"""

    content = replace_once(content, old_did_select, new_did_select, "didSelectItemAt")

    with open(swift_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def patch_game_vc(swift_path: str) -> None:
    """Patch GameViewController.swift to add fullscreen landscape mode with toggleable overlay controls."""
    with open(swift_path, "r", encoding="utf-8") as f:
        content = f.read()

    content = replace_once(
        content,
        """enum GameLayoutMode {
    case ngage      // Landscape: D-pad left, screen center, numpad right
    // Future: .classic   — Portrait: screen top, keyboard bottom
    // Future: .fullscreen — Landscape: screen fills, overlay controls
}""",
        """enum GameLayoutMode {
    case ngage      // Landscape: D-pad left, screen center, numpad right
    case fullscreen // Landscape: screen fills, translucent overlay controls
}""",
        "enum GameLayoutMode",
    )

    content = replace_once(
        content,
        """    init(jarPath: String, appName: String, appIcon: UIImage,
         canvasWidth: Int = 240, canvasHeight: Int = 320,
         render3dScale: Int = 3, fpsLimit: Int = 0,
         layoutMode: GameLayoutMode = .ngage) {
        self.jarPath = jarPath
        self.appName = appName
        self.appIcon = appIcon
        self.canvasWidth = canvasWidth
        self.canvasHeight = canvasHeight
        self.render3dScale = render3dScale
        self.fpsLimit = fpsLimit
        self.layoutMode = layoutMode
        super.init(nibName: nil, bundle: nil)
    }""",
        """    init(jarPath: String, appName: String, appIcon: UIImage,
         canvasWidth: Int = 240, canvasHeight: Int = 320,
         render3dScale: Int = 3, fpsLimit: Int = 0,
         layoutMode: GameLayoutMode? = nil) {
        self.jarPath = jarPath
        self.appName = appName
        self.appIcon = appIcon
        self.canvasWidth = canvasWidth
        self.canvasHeight = canvasHeight
        self.render3dScale = render3dScale
        self.fpsLimit = fpsLimit
        self.layoutMode = layoutMode ?? (canvasWidth > canvasHeight ? .fullscreen : .ngage)
        super.init(nibName: nil, bundle: nil)
    }""",
        "GameViewController.init",
    )

    content = replace_once(
        content,
        "    private var alertTimeoutWork: DispatchWorkItem?",
        """    private var alertTimeoutWork: DispatchWorkItem?
    private let keypadToggleButton = UIButton(type: .system)
    private var keypadOverlayHidden = true""",
        "alertTimeoutWork property",
    )

    content = replace_once(
        content,
        """    override var supportedInterfaceOrientations: UIInterfaceOrientationMask {
        switch layoutMode {
        case .ngage: return .landscape
        }
    }""",
        """    override var supportedInterfaceOrientations: UIInterfaceOrientationMask {
        switch layoutMode {
        case .ngage, .fullscreen: return .landscape
        }
    }""",
        "supportedInterfaceOrientations",
    )

    content = replace_once(
        content,
        """        switch layoutMode {
        case .ngage: setupNGageLayout()
        }""",
        """        switch layoutMode {
        case .ngage: setupNGageLayout()
        case .fullscreen: setupFullscreenLayout()
        }""",
        "viewDidLoad layoutMode switch",
    )

    fullscreen_method = """    private func setupFullscreenLayout() {
        let joystick = JoystickView()
        let numpad = NumpadView()
        self.joystickView = joystick
        self.numpadView = numpad

        joystick.alpha = 0.55
        numpad.alpha = 0.55
        lskButton.alpha = 0.65
        rskButton.alpha = 0.65

        joystick.isHidden = keypadOverlayHidden
        numpad.isHidden = keypadOverlayHidden
        lskButton.isHidden = keypadOverlayHidden
        rskButton.isHidden = keypadOverlayHidden

        for v: UIView in [emulatorView, joystick, numpad, lskButton, rskButton, formView, listView, backButton, keypadToggleButton] {
            v.translatesAutoresizingMaskIntoConstraints = false
            view.addSubview(v)
        }

        formView.isHidden = true
        listView.isHidden = true

        for (btn, title) in [(lskButton, "L"), (rskButton, "R")] {
            btn.setTitle(title, for: .normal)
            btn.titleLabel?.font = .systemFont(ofSize: 16, weight: .medium)
            btn.setTitleColor(.white, for: .normal)
            btn.backgroundColor = UIColor(white: 0.12, alpha: 0.85)
            btn.layer.cornerRadius = 10
            btn.layer.borderColor = UIColor(white: 1, alpha: 0.18).cgColor
            btn.layer.borderWidth = 1
            btn.addTarget(self, action: #selector(softKeyDown(_:)), for: .touchDown)
            btn.addTarget(self, action: #selector(softKeyUp(_:)),
                          for: [.touchUpInside, .touchUpOutside, .touchCancel])
        }
        lskButton.tag = -6
        rskButton.tag = -7

        backButton.setTitle("  \\u{2715}  ", for: .normal)
        backButton.titleLabel?.font = .systemFont(ofSize: 18, weight: .medium)
        backButton.backgroundColor = UIColor(white: 0.15, alpha: 0.75)
        backButton.setTitleColor(.white, for: .normal)
        backButton.layer.cornerRadius = 10
        backButton.layer.borderColor = UIColor(white: 1, alpha: 0.15).cgColor
        backButton.layer.borderWidth = 1
        backButton.addTarget(self, action: #selector(backTapped), for: .touchUpInside)

        keypadToggleButton.setTitle(" \\u{2328} ", for: .normal)
        keypadToggleButton.titleLabel?.font = .systemFont(ofSize: 18, weight: .medium)
        keypadToggleButton.backgroundColor = UIColor(white: 0.15, alpha: 0.75)
        keypadToggleButton.setTitleColor(.white, for: .normal)
        keypadToggleButton.layer.cornerRadius = 10
        keypadToggleButton.layer.borderColor = UIColor(white: 1, alpha: 0.15).cgColor
        keypadToggleButton.layer.borderWidth = 1
        keypadToggleButton.addTarget(self, action: #selector(toggleKeypadOverlay), for: .touchUpInside)

        let canvasRatio = CGFloat(emulatorView.canvasWidth) / CGFloat(emulatorView.canvasHeight)
        let fillWidth = emulatorView.widthAnchor.constraint(equalTo: view.widthAnchor)
        fillWidth.priority = .defaultHigh
        let fillHeight = emulatorView.heightAnchor.constraint(equalTo: view.heightAnchor)
        fillHeight.priority = .defaultHigh

        NSLayoutConstraint.activate([
            emulatorView.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            emulatorView.centerYAnchor.constraint(equalTo: view.centerYAnchor),
            emulatorView.widthAnchor.constraint(lessThanOrEqualTo: view.widthAnchor),
            emulatorView.heightAnchor.constraint(lessThanOrEqualTo: view.heightAnchor),
            fillWidth,
            fillHeight,
            emulatorView.widthAnchor.constraint(equalTo: emulatorView.heightAnchor, multiplier: canvasRatio),

            joystick.leadingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.leadingAnchor, constant: 12),
            joystick.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -12),
            joystick.widthAnchor.constraint(equalTo: view.heightAnchor, multiplier: 0.36),
            joystick.heightAnchor.constraint(equalTo: joystick.widthAnchor),

            numpad.trailingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.trailingAnchor, constant: -12),
            numpad.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -12),
            numpad.widthAnchor.constraint(equalTo: view.heightAnchor, multiplier: 0.34),
            numpad.heightAnchor.constraint(equalTo: numpad.widthAnchor, multiplier: 1.33),

            lskButton.leadingAnchor.constraint(equalTo: joystick.trailingAnchor, constant: 10),
            lskButton.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -12),
            lskButton.widthAnchor.constraint(equalToConstant: 56),
            lskButton.heightAnchor.constraint(equalToConstant: 36),

            rskButton.trailingAnchor.constraint(equalTo: numpad.leadingAnchor, constant: -10),
            rskButton.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -12),
            rskButton.widthAnchor.constraint(equalToConstant: 56),
            rskButton.heightAnchor.constraint(equalToConstant: 36),

            formView.topAnchor.constraint(equalTo: view.topAnchor),
            formView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            formView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            formView.bottomAnchor.constraint(equalTo: view.bottomAnchor),

            listView.topAnchor.constraint(equalTo: view.topAnchor),
            listView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            listView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            listView.bottomAnchor.constraint(equalTo: view.bottomAnchor),

            backButton.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 6),
            backButton.leadingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.leadingAnchor, constant: 6),

            keypadToggleButton.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 6),
            keypadToggleButton.trailingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.trailingAnchor, constant: -6),
        ])

        view.bringSubviewToFront(formView)
        view.bringSubviewToFront(listView)
        view.bringSubviewToFront(backButton)
        view.bringSubviewToFront(keypadToggleButton)
    }

    @objc private func toggleKeypadOverlay() {
        keypadOverlayHidden.toggle()
        let hidden = keypadOverlayHidden
        joystickView?.isHidden = hidden
        numpadView?.isHidden = hidden
        lskButton.isHidden = hidden
        rskButton.isHidden = hidden
    }

    // MARK: - Soft keys"""

    content = replace_once(
        content,
        "    // MARK: - Soft keys",
        fullscreen_method,
        "// MARK: - Soft keys",
    )

    content = replace_once(
        content,
        """    func showCanvasView() {
        emulatorView.isHidden = false
        joystickView?.isHidden = false
        numpadView?.isHidden = false
        formView.isHidden = true
        listView.isHidden = true
        numpadView?.updateCommands()
    }

    func showFormView() {
        formView.buildFromNativeData()
        formView.isHidden = false
        emulatorView.isHidden = true
        joystickView?.isHidden = true
        numpadView?.isHidden = true
        listView.isHidden = true
    }

    func showListView() {
        listView.buildFromNativeData()
        listView.isHidden = false
        emulatorView.isHidden = true
        joystickView?.isHidden = true
        numpadView?.isHidden = true
        formView.isHidden = true
    }""",
        """    func showCanvasView() {
        emulatorView.isHidden = false
        let hideControls = (layoutMode == .fullscreen && keypadOverlayHidden)
        joystickView?.isHidden = hideControls
        numpadView?.isHidden = hideControls
        lskButton.isHidden = hideControls
        rskButton.isHidden = hideControls
        formView.isHidden = true
        listView.isHidden = true
        numpadView?.updateCommands()
    }

    func showFormView() {
        formView.buildFromNativeData()
        formView.isHidden = false
        emulatorView.isHidden = true
        joystickView?.isHidden = true
        numpadView?.isHidden = true
        lskButton.isHidden = true
        rskButton.isHidden = true
        listView.isHidden = true
    }

    func showListView() {
        listView.buildFromNativeData()
        listView.isHidden = false
        emulatorView.isHidden = true
        joystickView?.isHidden = true
        numpadView?.isHidden = true
        lskButton.isHidden = true
        rskButton.isHidden = true
        formView.isHidden = true
    }""",
        "showCanvasView/showFormView/showListView",
    )

    with open(swift_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def patch_displayable_and_j2me_api(jarbox_dir: str) -> None:
    """Fix Displayable default width/height (240x320 -> Display.getScreenWidth/Height) and update j2me_api.jar."""
    displayable_java = os.path.join(
        jarbox_dir, "j2me_api", "src", "javax", "microedition", "lcdui", "Displayable.java"
    )
    jars_dir = os.path.join(jarbox_dir, "J2MEEmulator", "Resources", "jars")
    j2me_api_jar = os.path.join(jars_dir, "j2me_api.jar")
    minijvm_rt_jar = os.path.join(jars_dir, "minijvm_rt.jar")

    with open(displayable_java, "r", encoding="utf-8") as f:
        content = f.read()

    content = replace_once(
        content,
        "    public int width = 240;\n    public int height = 320;",
        "    public int width = Display.getScreenWidth();\n    public int height = Display.getScreenHeight();",
        "Displayable.java width/height",
    )

    with open(displayable_java, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)

    with tempfile.TemporaryDirectory() as tmp_dir:
        cp = f"{minijvm_rt_jar}{os.pathsep}{j2me_api_jar}"
        subprocess.run(
            ["javac", "--release", "8", "-cp", cp, "-d", tmp_dir, displayable_java],
            check=True,
        )
        subprocess.run(
            ["jar", "uf", j2me_api_jar, "-C", tmp_dir, "javax/microedition/lcdui/Displayable.class"],
            check=True,
        )

    print("Patched Displayable.class inside j2me_api.jar for dynamic screen dimensions")


def install_app_icon(src_icon: str, dest_icon: str) -> None:
    """Install AppIcon at 1024x1024 required by Xcode actool, resizing when possible."""
    if shutil.which("sips"):
        subprocess.run(
            ["sips", "-z", "1024", "1024", "-s", "format", "png", src_icon, "--out", dest_icon],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        print(f"Resized {os.path.basename(src_icon)} to 1024x1024 via sips")
        return

    try:
        from PIL import Image
    except ImportError:
        Image = None

    if Image is not None:
        with Image.open(src_icon) as img:
            resized = img.convert("RGBA").resize((1024, 1024), Image.LANCZOS)
            resized.save(dest_icon, format="PNG")
        print(f"Resized {os.path.basename(src_icon)} to 1024x1024 via Pillow")
        return

    with open(src_icon, "rb") as f:
        header = f.read(24)
    if len(header) == 24 and header[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", header[16:24])
        if (w, h) == (1024, 1024):
            shutil.copy2(src_icon, dest_icon)
            return

    print("WARNING: Neither sips nor Pillow is available and icon is not 1024x1024; keeping default AppIcon.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Customize JarBox iOS project for Ngoc Rong Offline.")
    parser.add_argument("--jarbox-dir", required=True, help="Path to cloned J2MEEmulator-iOS repo.")
    parser.add_argument("--game-jar", required=True, help="Path to NgocRongOffline.jar.")
    parser.add_argument("--icon", default="", help="Optional path to icon.png.")
    parser.add_argument("--app-name", default="Ngoc Rong Offline", help="Display name for Info.plist.")
    parser.add_argument("--bundle-id", default="com.dragonballoffline.ios", help="Bundle identifier.")
    parser.add_argument("--default-width", type=int, default=960, help="Default canvas width for Ngoc Rong Offline.")
    parser.add_argument("--default-height", type=int, default=540, help="Default canvas height for Ngoc Rong Offline.")
    args = parser.parse_args()

    jarbox_dir = os.path.abspath(args.jarbox_dir)
    if not os.path.isfile(args.game_jar):
        raise FileNotFoundError(f"Game JAR not found: {args.game_jar}")

    dest_jar = os.path.join(jarbox_dir, "J2MEEmulator", "Resources", "jars", "NgocRongOffline.jar")
    os.makedirs(os.path.dirname(dest_jar), exist_ok=True)
    shutil.copy2(args.game_jar, dest_jar)

    if args.icon and os.path.isfile(args.icon):
        dest_icon = os.path.join(
            jarbox_dir, "J2MEEmulator", "Resources", "Assets.xcassets", "AppIcon.appiconset", "icon.png"
        )
        if os.path.isdir(os.path.dirname(dest_icon)):
            install_app_icon(args.icon, dest_icon)

    patch_displayable_and_j2me_api(jarbox_dir)
    patch_pbxproj(os.path.join(jarbox_dir, "J2MEEmulator.xcodeproj", "project.pbxproj"), args.bundle_id)
    patch_info_plist(os.path.join(jarbox_dir, "J2MEEmulator", "SupportingFiles", "Info.plist"), args.app_name)
    patch_apps_list_vc(
        os.path.join(jarbox_dir, "J2MEEmulator", "UI", "AppsListViewController.swift"),
        args.default_width,
        args.default_height,
    )
    patch_game_vc(os.path.join(jarbox_dir, "J2MEEmulator", "UI", "GameViewController.swift"))
    print(f"Successfully patched JarBox at {jarbox_dir} with {os.path.basename(args.game_jar)}")


if __name__ == "__main__":
    main()
