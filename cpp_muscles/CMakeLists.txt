cmake_minimum_required(VERSION 3.18)
project(ruth_cpp_muscles LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(pybind11 CONFIG REQUIRED)

pybind11_add_module(ruth_muscles
    src/bindings.cpp
    src/modulo_habilidades.cpp
)

set_target_properties(ruth_muscles PROPERTIES PREFIX "")
set_target_properties(ruth_muscles PROPERTIES OUTPUT_NAME "ruth_muscles")

if (WIN32)
  target_link_libraries(ruth_muscles PRIVATE user32 gdi32)
endif()

