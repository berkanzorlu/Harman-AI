/*****
Author: Harman AI Codex Team
Purpose: Manage system tray icon and global hotkeys.
TODOs:
    - Implement Windows Forms notify icon integration.
    - Handle global hotkeys to pause or terminate assistant.
*****/
using System;

namespace HarmanAI.UI
{
    public class TrayIconManager
    {
        public void Initialize()
        {
            // TODO: Implement actual tray icon initialization.
        }

        public event EventHandler? PauseRequested;
        public event EventHandler? TerminateRequested;

        protected virtual void OnPauseRequested()
        {
            PauseRequested?.Invoke(this, EventArgs.Empty);
        }

        protected virtual void OnTerminateRequested()
        {
            TerminateRequested?.Invoke(this, EventArgs.Empty);
        }
    }
}
