cmake_minimum_required(VERSION 3.20)
project(HarmanAgentService LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(harman_agent STATIC
    src/AgentService.cpp
)

target_include_directories(harman_agent PUBLIC include)

target_compile_definitions(harman_agent PRIVATE UNICODE _UNICODE)
