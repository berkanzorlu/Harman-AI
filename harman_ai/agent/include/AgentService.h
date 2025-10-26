#pragma once

#include <string>

namespace harman::agent {

class AgentService {
public:
    bool start();
    void stop();
    bool execute_command(const std::wstring& command);
};

}
