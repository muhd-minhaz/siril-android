# Siril Android - native build
# Compiles Siril's engine (src/* minus gui/*) plus its bundled subprojects
# into libsiril.so, driven from Kotlin via JNI.

cmake_minimum_required(VERSION 3.22.1)
project(siril_android LANGUAGES C CXX)

set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Siril source tree (copied into project)
set(SIRIL_ROOT ${CMAKE_CURRENT_SOURCE_DIR}/../../../../../siril)
set(SIRIL_SRC  ${SIRIL_ROOT}/src)

# Dependency prefix (Termux packages extracted here, see deps/). Override with
# the SIRIL_DEPS_ROOT environment variable, or pass -DSIRIL_DEPS_ROOT=... .
# The default is the checkout's own deps/ directory, which is what
# tools/fetch_deps.py populates.
get_filename_component(_repo_root "${CMAKE_CURRENT_SOURCE_DIR}/../../../../.." ABSOLUTE)
if(DEFINED ENV{SIRIL_DEPS_ROOT})
    set(SIRIL_DEPS_ROOT "$ENV{SIRIL_DEPS_ROOT}" CACHE PATH "Native dependency root")
else()
    set(SIRIL_DEPS_ROOT "${_repo_root}/deps" CACHE PATH "Native dependency root")
endif()

set(DEPS_PREFIX "${SIRIL_DEPS_ROOT}/${ANDROID_ABI}"
    CACHE PATH "Prefix where Android deps are installed")

# OpenCV Android SDK
set(OpenCV_DIR "${SIRIL_DEPS_ROOT}/opencv/OpenCV-android-sdk/sdk/native/jni"
    CACHE PATH "OpenCV Android SDK jni dir")

include_directories(
    ${CMAKE_CURRENT_SOURCE_DIR}/shim        # libintl.h shim
    ${CMAKE_CURRENT_SOURCE_DIR}            # config.h, git-version.h
    ${SIRIL_SRC}
    ${SIRIL_ROOT}/subprojects/yyjson/src
    ${SIRIL_ROOT}/subprojects/htmesh
    ${SIRIL_ROOT}/subprojects/healpix_cxx
    ${SIRIL_ROOT}/subprojects/librtprocess/src/include
    ${SIRIL_ROOT}/subprojects/kplot
    ${DEPS_PREFIX}/include
    ${DEPS_PREFIX}/include/glib-2.0
    ${DEPS_PREFIX}/lib/glib-2.0/include
    ${DEPS_PREFIX}/include/harfbuzz
    ${DEPS_PREFIX}/include/wcslib-8.10
    ${DEPS_PREFIX}/include/gio-unix-2.0
    ${DEPS_PREFIX}/include/cairo
    ${DEPS_PREFIX}/include/pango-1.0
    ${DEPS_PREFIX}/include/atk-1.0
    ${DEPS_PREFIX}/include/gdk-pixbuf-2.0
    ${DEPS_PREFIX}/include/gtk-3.0
)

# OpenCV Android SDK
find_package(OpenCV QUIET)
if(OpenCV_FOUND)
    include_directories(${OpenCV_INCLUDE_DIRS})
endif()

# ---------------------------------------------------------------------------
# Siril sources (generated list, GUI excluded)
# ---------------------------------------------------------------------------
set(SIRIL_SRCS ${CMAKE_CURRENT_SOURCE_DIR}/jni_bridge.cpp
               ${CMAKE_CURRENT_SOURCE_DIR}/libintl_shim.c
               ${CMAKE_CURRENT_SOURCE_DIR}/shm_shim.c
               ${CMAKE_CURRENT_SOURCE_DIR}/headless_gui.c
               ${CMAKE_CURRENT_SOURCE_DIR}/gui_stubs.c)
file(STRINGS ${CMAKE_CURRENT_SOURCE_DIR}/../../../../../SIRIL_SOURCES.txt SIRIL_FILES)
foreach(f ${SIRIL_FILES})
    list(APPEND SIRIL_SRCS ${SIRIL_SRC}/${f})
endforeach()

# Bundled subprojects
file(GLOB YYJSON_SRCS ${SIRIL_ROOT}/subprojects/yyjson/src/yyjson.c)
file(GLOB HTMESH_SRCS ${SIRIL_ROOT}/subprojects/htmesh/*.cpp ${SIRIL_ROOT}/subprojects/htmesh/*.c)
list(FILTER HTMESH_SRCS EXCLUDE REGEX "test-htmesh")
file(GLOB HEALPIX_SRCS ${SIRIL_ROOT}/subprojects/healpix_cxx/*.cc)
file(GLOB KPLOT_SRCS ${SIRIL_ROOT}/subprojects/kplot/*.c)
list(FILTER KPLOT_SRCS EXCLUDE REGEX "test-reallocarray")
file(GLOB RTP_SRCS ${SIRIL_ROOT}/subprojects/librtprocess/src/*/*.cc)

add_library(siril SHARED
    ${SIRIL_SRCS}
    ${YYJSON_SRCS}
    ${HTMESH_SRCS}
    ${HEALPIX_SRCS}
    ${KPLOT_SRCS}
    ${RTP_SRCS}
)

target_compile_definitions(siril PRIVATE
    HAVE_CONFIG_H
    ANDROID
)

target_link_options(siril PRIVATE -Wl,--error-limit=0 -fopenmp)
target_compile_options(siril PRIVATE -fopenmp -Wno-error=format-security -Wno-format-security
    -Wno-implicit-function-declaration -Wno-implicit-int)

# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------
set(D ${DEPS_PREFIX}/lib)

target_link_libraries(siril
    log
    android
    z
    m
    dl
    ${D}/libglib-2.0.so
    ${D}/libgobject-2.0.so
    ${D}/libgmodule-2.0.so
    ${D}/libgio-2.0.so
    ${D}/libgthread-2.0.so
    ${D}/libgtk-3.so
    ${D}/libgdk-3.so
    ${D}/libgdk_pixbuf-2.0.so
    ${D}/libpango-1.0.so
    ${D}/libpangocairo-1.0.so
    ${D}/libatk-1.0.so
    ${D}/libgsl.so
    ${D}/libgslcblas.so
    ${D}/liblcms2.so
    ${D}/libwcs.so
    ${D}/libfftw3f.so
    ${D}/libfftw3f_threads.so
    ${D}/libcfitsio.so
    ${D}/libcairo.so
    ${D}/libpixman-1.so
    ${D}/libpng16.so
    ${D}/libjpeg.so
    ${D}/libtiff.so
    ${D}/libjxl.so
    ${D}/libjxl_threads.so
    ${D}/libXISF.so
    ${D}/libheif.so
    ${D}/libraw.so
    ${D}/libraw_r.so
    ${D}/libexiv2.so
    ${D}/libcurl.so
    ${D}/libiconv.so
    ${D}/libpcre2-8.so
    ${D}/libffi.so
    ${D}/libexpat.so
    ${D}/libbz2.so
    ${D}/liblzma.so
    ${D}/libzstd.so
    ${D}/libX11.so
    ${D}/libxcb.so
    ${D}/libXext.so
    ${D}/libXrender.so
    ${OpenCV_LIBS}
)
