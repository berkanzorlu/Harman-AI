/*****
Author: Harman AI Codex Team
Purpose: Dialog requesting runtime permissions from user.
TODOs:
    - Bind to security.AuthGate for consent handling.
    - Localize UI text for multi-language support.
*****/
using System.Windows;

namespace HarmanAI.UI
{
    public partial class PermissionsDialog : Window
    {
        public string RequestDescription { get; set; } = string.Empty;

        public PermissionsDialog()
        {
            InitializeComponent();
        }

        private void OnApprove(object sender, RoutedEventArgs e)
        {
            DialogResult = true;
            Close();
        }

        private void OnDeny(object sender, RoutedEventArgs e)
        {
            DialogResult = false;
            Close();
        }
    }
}
