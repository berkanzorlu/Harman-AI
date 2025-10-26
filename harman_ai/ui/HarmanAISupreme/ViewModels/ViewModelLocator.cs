using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using System.Collections.ObjectModel;

namespace HarmanAISupreme.ViewModels;

public sealed partial class ViewModelLocator
{
    public static ViewModelLocator Instance { get; } = new();

    public MainViewModel Main { get; } = new();
}

public partial class MainViewModel : ObservableObject
{
    public ObservableCollection<NavigationItem> NavigationItems { get; } = new(
        new[]
        {
            new NavigationItem("Dashboard", "dashboard"),
            new NavigationItem("Görevler", "tasks"),
            new NavigationItem("Video QA", "video"),
            new NavigationItem("Memory", "memory"),
            new NavigationItem("Ayarlar", "settings"),
        });

    public ObservableCollection<ActivityEntry> ActivityLog { get; } = new();
    public ObservableCollection<CommandHistoryItem> RecentCommands { get; } = new();

    public IRelayCommand<string> NavigateCommand => new RelayCommand<string>(route =>
    {
        ActivityLog.Add(new ActivityEntry($"Navigasyon", $"{route} sekmesine geçildi"));
    });
}

public sealed class NavigationItem
{
    public NavigationItem(string title, string route)
    {
        Title = title;
        Route = route;
    }

    public string Title { get; }
    public string Route { get; }
}

public sealed class ActivityEntry
{
    public ActivityEntry(string title, string detail)
    {
        Title = title;
        Detail = detail;
    }

    public string Title { get; }
    public string Detail { get; }
}

public sealed class CommandHistoryItem
{
    public CommandHistoryItem(string command, string result)
    {
        Command = command;
        Result = result;
    }

    public string Command { get; }
    public string Result { get; }
}
