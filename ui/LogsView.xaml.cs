/*****
Author: Harman AI Codex Team
Purpose: Display action history logs in the UI.
TODOs:
    - Bind to security.AuditLogger data source.
    - Support filtering and export functionality.
*****/
using System.Collections.ObjectModel;
using System.Windows.Controls;

namespace HarmanAI.UI
{
    public partial class LogsView : UserControl
    {
        public ObservableCollection<string> Logs { get; } = new();

        public LogsView()
        {
            InitializeComponent();
            Logs.Add("Audit log stub entry");
        }
    }
}
