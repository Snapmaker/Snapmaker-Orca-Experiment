# OpenCV 4.6 checks the processor to select its bundled libpng's NEON sources.
# For a single arm64 slice on Intel, CMake can still report the host CPU.
if(APPLE AND CMAKE_OSX_ARCHITECTURES STREQUAL "arm64" AND CMAKE_SYSTEM_PROCESSOR STREQUAL "x86_64")
    set(CMAKE_SYSTEM_PROCESSOR arm64)
endif()
