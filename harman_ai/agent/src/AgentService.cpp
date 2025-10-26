#include "AgentService.h"

#include <windows.h>

namespace harman::agent {

bool AgentService::start() {
    // TODO: register Windows service hooks
    return true;
}

void AgentService::stop() {
    // TODO: stop service threads
}

bool AgentService::execute_command(const std::wstring& command) {
    STARTUPINFOW si{};
    PROCESS_INFORMATION pi{};
    si.cb = sizeof(si);
    if (!CreateProcessW(nullptr, const_cast<LPWSTR>(command.c_str()), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi)) {
        return false;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return true;
}

}  // namespace harman::agent
