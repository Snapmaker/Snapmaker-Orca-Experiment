# OpenCV 4.6 uses CMAKE_SYSTEM_PROCESSOR to select its bundled libpng's NEON
# sources and CPU baseline. When cross-compiling a single macOS slice, CMake
# reports the host CPU instead of the target architecture.
if(APPLE AND CMAKE_OSX_ARCHITECTURES MATCHES "^(arm64|x86_64)$"
   AND NOT CMAKE_SYSTEM_PROCESSOR STREQUAL CMAKE_OSX_ARCHITECTURES)
    set(CMAKE_SYSTEM_PROCESSOR "${CMAKE_OSX_ARCHITECTURES}")
endif()
