<html>
<body>
<!--StartFragment--><html><head></head><body><h1>RightDock v1.5.0</h1>
<p>A lightweight, auto-hiding dock for the right edge of your screen on Windows — pin your favorite apps, launch them with one click, and reorder them with drag-and-drop. Built with a frosted-glass acrylic look that blends into your desktop.</p>
<p>Old<img src="https://drive.google.com/uc?export=view&id=1Mjv61RB9QlfqSfQx46az66LdcPY_b6Z6" width=400px>
 New<img src="https://drive.google.com/uc?export=view&id=1nsVst39842pG6Y8Y3ytqV7v4sKLkoiPl" alt="Image" width=300px></p>

<hr>
<h2>✨ Features</h2>
<ul>
<li><strong>Auto-hide right-edge dock</strong> — slides out when you move your mouse to the right edge of the screen, slides back in when you move away</li>
<li><strong>Pin unlimited apps</strong> — regular <code>.exe</code> programs, Microsoft Store apps, or protocol links</li>
<li><strong>Drag-and-drop reordering</strong> — click and drag any icon to rearrange your dock</li>
<li><strong>Right-click context menu</strong> — quick access to per-app options (see below)</li>
<li><strong>Custom icons</strong> — use <code>.ico</code>, <code>.png</code>, or <code>.jpg</code> files, including animated <code>.ico</code> frames</li>
<li><strong>Frosted acrylic background</strong> with rounded corners (Windows 10 1803+ / Windows 11)</li>
<li><strong>Persistent settings</strong> — your pinned apps are saved automatically and restored on next launch</li>
<li><strong>No installer needed</strong> — single portable <code>.exe</code>, no admin rights required</li>
</ul>
<p><img src="https://drive.google.com/uc?export=view&id=14E_ARUIEGMQcNt5R7q2aeV9MY8GnxgBe" height=400px alt="RightDock screenshot — right-click menu">
</p>
<hr>
<h2>📥 Download</h2>
<p>Download <code>RightDock.exe</code> from the <strong>Assets</strong> section below and run it — no installation required.</p>
<blockquote>
<p>⚠️ Windows SmartScreen may flag the app as unrecognized since it isn't code-signed. Click <strong>More info → Run anyway</strong> to launch it.</p>
</blockquote>
<hr>
<h2>🚀 Getting Started — Adding Apps</h2>
<ol>
<li>Move your mouse to the <strong>right edge of the screen</strong> to open the dock.</li>
<li>Click the <strong>➕ (plus)</strong> button at the bottom of the dock.</li>
<li>In the <strong>Pin an App</strong> dialog:
<ul>
<li>Enter an <strong>App name</strong>.</li>
<li>Choose a <strong>Launch type</strong>:
<ul>
<li><strong>Regular .exe app</strong> — browse to or paste the path of any executable.</li>
<li><strong>Microsoft Store / protocol</strong> — set the launcher (usually <code>C:\Windows\explorer.exe</code>) and the App ID / protocol argument (find this via <code>Win + R</code> → <code>shell:AppsFolder</code> → right-click the app → <strong>Create shortcut</strong> → check the shortcut's <strong>Target</strong> field).</li>
<li> For Microsoft Store Apps as they do not have .exe file -><li> In Terminal Type Get-StartApps | Where-Object {$_.Name -like "*app-name*"}</li><li>Eg. Get-StartApps | Where-Object {$_.Name -like "*chatgpt*"}</li><li>Copy the target Displayed and paste in the App ID arguments</li><li>Add <b>shell:AppsFolder\</b> at front of the pasted target</li><i>Example available in Edit App Screenshot</i></li>
</ul>
</li>
<li>Optionally choose a custom <strong>icon</strong> (<code>.ico</code>, <code>.png</code>, or <code>.jpg</code>).</li>
</ul>
</li>
<li>Click <strong>Pin App</strong>.</li>
</ol>
<p>Your app now appears as an icon in the dock and will reopen automatically every time you start RightDock.</p>
<p><img src="https://drive.google.com/uc?export=view&id=1MMGU804ksAl_oEmsIY5Umd8CNvRADrk8" width=400px>
<img src="https://drive.google.com/uc?export=view&id=1V6xFl9P9CYPPtTjTAeqEVXCNrJxp5egh" width=400px>
</p>
<hr>
<h2>🖱️ Right-Click Options</h2>
<p>Right-click any pinned icon to access:</p>

Option | Description
-- | --
▶ Open | Launches the app (same as left-click)
✏️ Edit app | Change the name, path, arguments, or launch type
🖼️ Change icon | Swap the icon image
⬆️ Move up / ⬇️ Move down | Reorder the icon in the dock (also possible by dragging)
🗑️ Delete from dock | Removes the app from the dock (asks for confirmation)


<p><img src="https://drive.google.com/uc?export=view&id=13WsUttzCjhVY67GbXcj5axLnKJQevJIi" width=400px>
</p>
<hr>
<h2>🎯 Tips</h2>
<ul>
<li><strong>Reordering</strong>: click and hold an icon, drag it up or down, and release to drop it in a new position.</li>
<li><strong>Hiding the dock</strong>: move your mouse away from the dock and it will auto-hide after a short delay.</li>
<li>Settings are stored at <code>%USERPROFILE%\.rightdock.json</code>; custom icons are copied to <code>%USERPROFILE%\.rightdock_icons\</code>.</li>
</ul>
<hr>
<h2>🐛 Known Issues / Notes</h2>
<ul>
<li>Acrylic blur and rounded corners require Windows 10 (build 1803+) or Windows 11; on older systems the dock falls back to a plain background.</li>
<li>If the app crashes, an error log is saved to <code>%USERPROFILE%\rightdock_error.txt</code>.</li>
</ul>
<hr>
<h2>📋 Changelog</h2>
<ul>
<li>Fixed a dark halo effect around icons</li>
</ul>
<hr>
</body></html><!--EndFragment-->
</body>
</html>
