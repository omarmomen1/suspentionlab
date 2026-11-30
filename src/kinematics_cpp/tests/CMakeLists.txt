set(GTEST_DIR "${CMAKE_SOURCE_DIR}/../../build/_deps/googletest-src")
if(EXISTS "${GTEST_DIR}/CMakeLists.txt")
    add_subdirectory("${GTEST_DIR}" "${CMAKE_BINARY_DIR}/_deps/googletest-build" EXCLUDE_FROM_ALL)
else()
    find_package(GTest REQUIRED)
endif()

add_executable(kinematics_tests
    test_solver.cpp
)
# find_package(GTest) exposes GTest::gtest_main (which also pulls libgtest). The bare name
# gtest_main links only libgtest_main and leaves testing::Test undefined on distro packages.
if(TARGET GTest::gtest_main)
    target_link_libraries(kinematics_tests PRIVATE kinematics_static GTest::gtest_main)
else()
    target_link_libraries(kinematics_tests PRIVATE kinematics_static gtest_main)
endif()
target_include_directories(kinematics_tests PRIVATE 
    ${EIGEN3_INCLUDE_DIR}
    ${CMAKE_SOURCE_DIR}/include
)

include(GoogleTest)
gtest_discover_tests(kinematics_tests)
