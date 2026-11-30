import ctypes
import json
import os
import shutil
import subprocess
import tkinter as tk
import uuid
from pathlib import Path
from tkinter import messagebox, ttk


WINDOW_TITLE = "Setup Launcher"
WINDOWS_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010)
SW_SHOWNORMAL = 1
CUSTOM_PROFILE_VERSION = 1
CUSTOM_PACKAGES = {
    "Visual Studio Community": "Microsoft.VisualStudio.Community",
    "Visual Studio Code": "Microsoft.VisualStudioCode",
    "Git": "Git.Git",
    "Python 3.13": "Python.Python.3.13",
    "Windows Terminal": "Microsoft.WindowsTerminal",
    "PowerShell 7": "Microsoft.PowerShell",
    "Node.js LTS": "OpenJS.NodeJS.LTS",
}
CUSTOM_EXTENSIONS = {
    "Python Extension Pack": "donjayamanne.python-extension-pack",
    "GitLens": "eamodio.gitlens",
    "C# Dev Kit": "ms-dotnettools.csdevkit",
}
COLOR_THEMES = (
    "Default Dark+",
    "Default Light+",
    "Default Dark Modern",
    "Default Light Modern",
    "Visual Studio Dark",
    "Visual Studio Light",
    "Monokai",
    "Monokai Dimmed",
    "Solarized Dark",
    "Solarized Light",
    "Quiet Light",
    "Abyss",
)


def get_template_directory() -> Path:
    app_data = os.environ.get("APPDATA")
    if not app_data:
        raise OSError("The APPDATA folder is unavailable.")
    return Path(app_data) / "SetupLauncher" / "templates"


def load_templates() -> list[tuple[Path, dict]]:
    directory = get_template_directory()
    if not directory.exists():
        return []

    templates = []
    for path in sorted(directory.glob("*.json")):
        try:
            profile = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"Could not read template {path.name}: {error}") from error
        if (
            not isinstance(profile, dict)
            or profile.get("version") != CUSTOM_PROFILE_VERSION
            or not isinstance(profile.get("name"), str)
        ):
            raise ValueError(f"Template {path.name} has an unsupported format.")
        templates.append((path, profile))
    return templates


def save_template(profile: dict, template_id: str | None = None) -> Path:
    directory = get_template_directory()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{template_id or uuid.uuid4().hex}.json"
    path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
    return path


def launch_custom_template(profile_path: Path) -> None:
    script_path = Path(__file__).resolve().with_name("custom_template.ps1")
    if not script_path.is_file():
        messagebox.showerror(
            WINDOW_TITLE,
            "Could not find custom_template.ps1 next to the launcher.",
        )
        return

    powershell = get_powershell()
    if powershell is None:
        messagebox.showerror(
            WINDOW_TITLE,
            "PowerShell was not found. Install Windows PowerShell or PowerShell 7.",
        )
        return

    try:
        subprocess.Popen(
            [
                powershell,
                "-NoExit",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
                "-ProfilePath",
                str(profile_path),
            ],
            cwd=script_path.parent,
            creationflags=WINDOWS_NEW_CONSOLE,
        )
    except OSError as error:
        messagebox.showerror(WINDOW_TITLE, f"Could not start PowerShell:\n{error}")


def open_template_editor(root: tk.Tk, refresh_templates) -> None:
    editor = tk.Toplevel(root)
    editor.title("Create custom template")
    editor.resizable(False, False)
    editor.configure(padx=16, pady=14)

    tk.Label(editor, text="Template name").grid(row=0, column=0, sticky="w")
    name_var = tk.StringVar()
    tk.Entry(editor, textvariable=name_var, width=38).grid(
        row=1, column=0, columnspan=2, sticky="ew", pady=(3, 10)
    )

    package_vars = {}
    extension_vars = {}
    tk.Label(editor, text="Apps to install", font=("Segoe UI", 10, "bold")).grid(
        row=2, column=0, sticky="w"
    )
    for index, (name, package_id) in enumerate(CUSTOM_PACKAGES.items()):
        selected = tk.BooleanVar(value=False)
        package_vars[package_id] = selected
        tk.Checkbutton(editor, text=name, variable=selected).grid(
            row=3 + index // 2, column=index % 2, sticky="w"
        )

    extension_row = 7
    tk.Label(editor, text="VS Code extensions", font=("Segoe UI", 10, "bold")).grid(
        row=extension_row, column=0, sticky="w", pady=(8, 0)
    )
    for index, (name, extension_id) in enumerate(CUSTOM_EXTENSIONS.items()):
        selected = tk.BooleanVar(value=False)
        extension_vars[extension_id] = selected
        tk.Checkbutton(editor, text=name, variable=selected).grid(
            row=extension_row + 1 + index // 2, column=index % 2, sticky="w"
        )

    settings_row = 10
    tk.Label(editor, text="Editor settings", font=("Segoe UI", 10, "bold")).grid(
        row=settings_row, column=0, sticky="w", pady=(8, 0)
    )
    theme_var = tk.StringVar(value="Default Dark+")
    tk.Label(editor, text="VS Code theme").grid(
        row=settings_row + 1, column=0, sticky="w"
    )
    ttk.Combobox(
        editor,
        textvariable=theme_var,
        values=COLOR_THEMES,
        state="readonly",
        width=25,
    ).grid(row=settings_row + 1, column=1, sticky="w")

    font_var = tk.IntVar(value=10)
    terminal_font_var = tk.IntVar(value=12)
    tk.Label(editor, text="VS Code font size (8–40)").grid(
        row=settings_row + 2, column=0, sticky="w"
    )
    tk.Spinbox(
        editor, from_=8, to=40, textvariable=font_var, width=8
    ).grid(row=settings_row + 2, column=1, sticky="w")
    tk.Label(editor, text="Terminal font size (8–40)").grid(
        row=settings_row + 3, column=0, sticky="w"
    )
    tk.Spinbox(
        editor, from_=8, to=40, textvariable=terminal_font_var, width=8
    ).grid(row=settings_row + 3, column=1, sticky="w")

    save_button = tk.Button(editor, text="Save template")
    save_button.grid(row=settings_row + 4, column=0, sticky="w", pady=(12, 0))
    tk.Button(editor, text="Cancel", command=editor.destroy).grid(
        row=settings_row + 4, column=1, sticky="e", pady=(12, 0)
    )

    def save() -> None:
        name = name_var.get().strip()
        if not name:
            messagebox.showerror(WINDOW_TITLE, "Enter a name for this template.", parent=editor)
            return
        try:
            font_size = font_var.get()
            terminal_font_size = terminal_font_var.get()
            if not (8 <= font_size <= 40 and 8 <= terminal_font_size <= 40):
                raise ValueError("Font sizes must be between 8 and 40.")
            profile = {
                "version": CUSTOM_PROFILE_VERSION,
                "name": name,
                "packages": [
                    package_id
                    for package_id, selected in package_vars.items()
                    if selected.get()
                ],
                "extensions": [
                    extension_id
                    for extension_id, selected in extension_vars.items()
                    if selected.get()
                ],
                "settings": {
                    "theme": theme_var.get(),
                    "fontSize": font_size,
                    "terminalFontSize": terminal_font_size,
                },
            }
            save_template(profile)
        except (OSError, ValueError, tk.TclError) as error:
            messagebox.showerror(WINDOW_TITLE, f"Could not save template:\n{error}", parent=editor)
            return
        editor.destroy()
        refresh_templates()

    save_button.configure(command=save)


def open_template_manager(root: tk.Tk) -> None:
    manager = tk.Toplevel(root)
    manager.title("Custom templates")
    manager.resizable(False, False)
    manager.configure(padx=16, pady=14)

    tk.Label(
        manager,
        text="Create reusable programming setups with selected apps and editor settings.",
        wraplength=390,
        justify="left",
    ).pack(anchor="w", pady=(0, 10))
    listing = tk.Listbox(manager, width=52, height=8, exportselection=False)
    listing.pack(fill="x")
    profiles: list[tuple[Path, dict]] = []

    def refresh() -> None:
        try:
            profiles[:] = load_templates()
        except (OSError, ValueError) as error:
            messagebox.showerror(WINDOW_TITLE, str(error), parent=manager)
            return
        listing.delete(0, tk.END)
        for _, profile in profiles:
            listing.insert(tk.END, profile["name"])

    def run_selected() -> None:
        selection = listing.curselection()
        if not selection:
            messagebox.showinfo(WINDOW_TITLE, "Select a template to run.", parent=manager)
            return
        launch_custom_template(profiles[selection[0]][0])

    def delete_selected() -> None:
        selection = listing.curselection()
        if not selection:
            messagebox.showinfo(WINDOW_TITLE, "Select a template to delete.", parent=manager)
            return
        path, profile = profiles[selection[0]]
        if messagebox.askyesno(
            WINDOW_TITLE,
            f"Delete the '{profile['name']}' template?",
            parent=manager,
        ):
            try:
                path.unlink()
            except OSError as error:
                messagebox.showerror(WINDOW_TITLE, f"Could not delete template:\n{error}", parent=manager)
                return
            refresh()

    buttons = tk.Frame(manager)
    buttons.pack(fill="x", pady=(10, 0))
    tk.Button(
        buttons,
        text="Create template",
        command=lambda: open_template_editor(root, refresh),
    ).pack(side="left")
    tk.Button(buttons, text="Run selected", command=run_selected).pack(
        side="left", padx=6
    )
    tk.Button(buttons, text="Delete selected", command=delete_selected).pack(side="left")
    refresh()


def get_powershell() -> str | None:
    return (
        shutil.which("powershell.exe")
        or shutil.which("powershell")
        or shutil.which("pwsh")
    )


def launch_script(script_name: str, *, elevated: bool = False) -> None:
    script_path = Path(__file__).resolve().with_name(script_name)
    if not script_path.is_file():
        messagebox.showerror(
            WINDOW_TITLE,
            f"Could not find {script_name} next to the launcher.",
        )
        return

    powershell = get_powershell()
    if powershell is None:
        messagebox.showerror(
            WINDOW_TITLE,
            "PowerShell was not found. Install Windows PowerShell or PowerShell 7.",
        )
        return

    arguments = [
        "-NoExit",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script_path),
    ]
    try:
        if elevated and not ctypes.windll.shell32.IsUserAnAdmin():
            shell_execute = ctypes.windll.shell32.ShellExecuteW
            shell_execute.restype = ctypes.c_void_p
            shell_execute.argtypes = [
                ctypes.c_void_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_wchar_p,
                ctypes.c_int,
            ]
            result = shell_execute(
                None,
                "runas",
                powershell,
                subprocess.list2cmdline(arguments),
                str(script_path.parent),
                SW_SHOWNORMAL,
            )
            if result <= 32:
                if result == 5:
                    messagebox.showinfo(WINDOW_TITLE, "Administrator approval was canceled.")
                else:
                    messagebox.showerror(
                        WINDOW_TITLE,
                        f"Could not start the elevated setup (Windows error {result}).",
                    )
        else:
            subprocess.Popen(
                [powershell, *arguments],
                cwd=script_path.parent,
                creationflags=WINDOWS_NEW_CONSOLE,
            )
    except OSError as error:
        messagebox.showerror(WINDOW_TITLE, f"Could not start PowerShell:\n{error}")


def main() -> None:
    root = tk.Tk()
    root.title(WINDOW_TITLE)
    root.resizable(False, False)
    root.configure(padx=22, pady=18)

    tk.Label(
        root,
        text="Choose a setup",
        font=("Segoe UI", 16, "bold"),
    ).pack(anchor="w")
    tk.Label(
        root,
        text=(
            "Each setup runs in its own PowerShell window. Review its prompts "
            "before accepting changes."
        ),
        justify="left",
        wraplength=380,
        font=("Segoe UI", 10),
    ).pack(anchor="w", pady=(6, 16))

    tk.Button(
        root,
        text="Programming setup",
        width=30,
        command=lambda: launch_script("programing.ps1"),
    ).pack(anchor="w", pady=4)
    tk.Label(
        root,
        text="Installs and configures developer tools and editor settings.",
        wraplength=380,
        justify="left",
        font=("Segoe UI", 9),
    ).pack(anchor="w", pady=(0, 10))

    tk.Button(
        root,
        text="Gaming setup (administrator)",
        width=30,
        command=lambda: (
            messagebox.askyesno(
                WINDOW_TITLE,
                "The gaming setup can change Windows settings and install apps.\n"
                "Continue and allow administrator access if requested?",
            )
            and launch_script("gaiming.ps1", elevated=True)
        ),
    ).pack(anchor="w", pady=4)
    tk.Label(
        root,
        text="May change Game Mode, power settings, or GPU scheduling.",
        wraplength=380,
        justify="left",
        font=("Segoe UI", 9),
    ).pack(anchor="w", pady=(0, 14))

    tk.Button(
        root,
        text="Custom templates",
        width=30,
        command=lambda: open_template_manager(root),
    ).pack(anchor="w", pady=4)
    tk.Label(
        root,
        text="Create, save, and run reusable programming setups.",
        wraplength=380,
        justify="left",
        font=("Segoe UI", 9),
    ).pack(anchor="w", pady=(0, 10))

    tk.Button(root, text="Close", width=12, command=root.destroy).pack(anchor="e")
    root.mainloop()


if __name__ == "__main__":
    main()
