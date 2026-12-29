#include <catch2/catch_test_macros.hpp>

#include "common_func/AppIdentity.hpp"
#include "libslic3r/LegacyConfigMigration.hpp"

#include <boost/filesystem.hpp>
#include <boost/nowide/convert.hpp>
#include <boost/nowide/fstream.hpp>
#include <nlohmann/json.hpp>

#include <chrono>
#include <sstream>
#include <string>

namespace fs = boost::filesystem;

namespace {

struct TempDir {
    fs::path path;
    explicit TempDir(const std::string& tag)
    {
        const auto stamp = std::chrono::steady_clock::now().time_since_epoch().count();
        path = fs::temp_directory_path() / ("orca_legacy_migration_" + tag + "_" + std::to_string(stamp));
        fs::create_directories(path);
    }
    ~TempDir()
    {
        boost::system::error_code ec;
        fs::remove_all(path, ec);
    }
};

void write_text(const fs::path& path, const std::string& text)
{
    fs::create_directories(path.parent_path());
    boost::nowide::ofstream ofs(path, std::ios::binary | std::ios::trunc);
    REQUIRE(ofs.is_open());
    ofs << text;
}

std::string read_text(const fs::path& path)
{
    boost::nowide::ifstream ifs(path, std::ios::binary);
    REQUIRE(ifs.is_open());
    std::ostringstream oss;
    oss << ifs.rdbuf();
    return oss.str();
}

} // namespace

TEST_CASE("LegacyConfigMigration copies user presets and sanitizes conf", "[legacy_migration]")
{
    TempDir tmp("normal");
    const fs::path legacy = tmp.path / "Snapmaker_Orca";
    const fs::path target = tmp.path / "Snapmaker_Orca_MCP_Plugin";

    write_text(legacy / "user/default/machine/MyPrinter.json", R"({"name":"MyPrinter"})");
    write_text(legacy / "user/default/filament/MyPLA.json", R"({"name":"MyPLA"})");
    write_text(legacy / "user/default/filament/base/MyBase.json", R"({"name":"MyBase"})");
    write_text(legacy / "user/default/process/MyProcess.json", R"({"name":"MyProcess"})");
    write_text(legacy / "user/12345/process/CloudProc.json", R"({"name":"CloudProc"})");

    // Non-migrated directories must be skipped.
    write_text(legacy / "system/Snapmaker.json", R"({"version":"1.0"})");
    write_text(legacy / "log/old.log", "log");
    write_text(legacy / "ota/pkg.zip", "zip");
    write_text(legacy / "orca_plugins/plugin.py", "print(1)");

    const std::string legacy_conf_text =
        "{\n"
        "  \"app\": {\n"
        "    \"language\": \"zh_CN\",\n"
        "    \"slicer_uuid\": \"11111111-2222-3333-4444-555555555555\",\n"
        "    \"last_backup_path\": \"C:\\\\Temp\\\\backup\",\n"
        "    \"associate_3mf\": \"true\",\n"
        "    \"associate_stl\": \"true\",\n"
        "    \"associate_step\": \"true\",\n"
        "    \"associate_gcode\": \"true\",\n"
        "    \"mcp_port\": \"13639\",\n"
        "    \"desktop_integration_app_path\": \"/home/u/.local/share/applications/Snapmaker_Orca.desktop\",\n"
        "    \"desktop_integration_icon_slicer_path\": \"/home/u/.local/share/icons/Snapmaker_Orca.png\",\n"
        "    \"desktop_integration_app_viewer_path\": \"/home/u/.local/share/applications/Snapmaker_OrcaGcodeViewer.desktop\",\n"
        "    \"desktop_integration_icon_viewer_path\": \"/home/u/.local/share/icons/Snapmaker_Orca-gcodeviewer.png\",\n"
        "    \"desktop_integration_URL_path\": \"/home/u/.local/share/applications/Snapmaker_OrcaURLProtocol-snapmaker-orca.desktop\"\n"
        "  },\n"
        "  \"models\": [{\"vendor\":\"Snapmaker\",\"model\":\"Snapmaker U1\",\"nozzle_diameter\":\"0.4\"}],\n"
        "  \"filaments\": [\"Generic PLA\"],\n"
        "  \"presets\": {\"machine\":\"Snapmaker U1 (0.4 nozzle)\"},\n"
        "  \"orca_presets\": [{\"machine\":\"Snapmaker U1 (0.4 nozzle)\",\"process\":\"0.20mm Standard\"}],\n"
        "  \"nozzle_volume_types\": {\"Snapmaker U1 (0.4 nozzle)\":\"Standard\"}\n"
        "}\n"
        "# MD5 checksum 0123456789ABCDEF0123456789ABCDEF\n";
    write_text(legacy / "Snapmaker_Orca.conf", legacy_conf_text);

    const auto res = Slic3r::migrate_legacy_config_if_needed(
        target, "Snapmaker_Orca_MCP_Plugin", legacy, "Snapmaker_Orca");

    REQUIRE(res.status == Slic3r::LegacyMigrationStatus::Migrated);
    REQUIRE(res.migrated_conf);
    REQUIRE(res.copied_user_files == 5);
    REQUIRE(res.warnings.empty());

    REQUIRE(fs::exists(target / "user/default/machine/MyPrinter.json"));
    REQUIRE(fs::exists(target / "user/default/filament/MyPLA.json"));
    REQUIRE(fs::exists(target / "user/default/filament/base/MyBase.json"));
    REQUIRE(fs::exists(target / "user/default/process/MyProcess.json"));
    REQUIRE(fs::exists(target / "user/12345/process/CloudProc.json"));

    REQUIRE_FALSE(fs::exists(target / "system"));
    REQUIRE_FALSE(fs::exists(target / "log"));
    REQUIRE_FALSE(fs::exists(target / "ota"));
    REQUIRE_FALSE(fs::exists(target / "orca_plugins"));
    REQUIRE(fs::exists(target / ".migrated_from_snapmaker_orca"));

    // Verify sanitized JSON config.
    const auto migrated_conf = nlohmann::json::parse(read_text(target / "Snapmaker_Orca_MCP_Plugin.conf"));
    REQUIRE(migrated_conf["app"]["language"] == "zh_CN");
    for (const char* key : {
             "slicer_uuid",
             "last_backup_path",
             "associate_3mf",
             "associate_stl",
             "associate_step",
             "associate_gcode",
             "mcp_port",
             "desktop_integration_app_path",
             "desktop_integration_icon_slicer_path",
             "desktop_integration_app_viewer_path",
             "desktop_integration_icon_viewer_path",
             "desktop_integration_URL_path",
         }) {
        REQUIRE_FALSE(migrated_conf["app"].contains(key));
    }
    REQUIRE(migrated_conf["filaments"][0] == "Generic PLA");
    REQUIRE(migrated_conf["presets"]["machine"] == "Snapmaker U1 (0.4 nozzle)");
    REQUIRE(migrated_conf["nozzle_volume_types"]["Snapmaker U1 (0.4 nozzle)"] == "Standard");

    // Legacy source must remain untouched.
    REQUIRE(read_text(legacy / "Snapmaker_Orca.conf") == legacy_conf_text);
}

TEST_CASE("LegacyConfigMigration is idempotent once initialized or sentinel exists", "[legacy_migration]")
{
    TempDir tmp("idempotent");
    const fs::path legacy = tmp.path / "Snapmaker_Orca";
    const fs::path target = tmp.path / "Snapmaker_Orca_MCP_Plugin";

    write_text(legacy / "user/default/process/Old.json", R"({"v":1})");
    write_text(legacy / "Snapmaker_Orca.conf", R"({"app":{"language":"zh_CN"}})");

    REQUIRE(Slic3r::migrate_legacy_config_if_needed(
                target, "Snapmaker_Orca_MCP_Plugin", legacy, "Snapmaker_Orca").status
            == Slic3r::LegacyMigrationStatus::Migrated);

    // Edit target and re-run: must not overwrite.
    write_text(target / "Snapmaker_Orca_MCP_Plugin.conf", R"({"app":{"language":"en_US"}})");
    write_text(legacy / "user/default/process/NewAfterMigration.json", R"({"v":2})");

    const auto again = Slic3r::migrate_legacy_config_if_needed(
        target, "Snapmaker_Orca_MCP_Plugin", legacy, "Snapmaker_Orca");
    REQUIRE(again.status == Slic3r::LegacyMigrationStatus::SkippedAlreadyInitialized);
    REQUIRE(read_text(target / "Snapmaker_Orca_MCP_Plugin.conf") == R"({"app":{"language":"en_US"}})");
    REQUIRE_FALSE(fs::exists(target / "user/default/process/NewAfterMigration.json"));

    // Deleting target conf while sentinel exists must still skip.
    fs::remove(target / "Snapmaker_Orca_MCP_Plugin.conf");
    REQUIRE(Slic3r::migrate_legacy_config_if_needed(
                target, "Snapmaker_Orca_MCP_Plugin", legacy, "Snapmaker_Orca").status
            == Slic3r::LegacyMigrationStatus::SkippedAlreadyInitialized);
}

TEST_CASE("LegacyConfigMigration handles missing legacy dir cleanly", "[legacy_migration]")
{
    TempDir tmp("missing");
    const fs::path legacy = tmp.path / "DoesNotExist";
    const fs::path target = tmp.path / "Snapmaker_Orca_MCP_Plugin";

    const auto res = Slic3r::migrate_legacy_config_if_needed(
        target, "Snapmaker_Orca_MCP_Plugin", legacy, "Snapmaker_Orca");
    REQUIRE(res.status == Slic3r::LegacyMigrationStatus::SkippedNoLegacyDir);
    REQUIRE(fs::exists(target / ".migrated_from_snapmaker_orca"));
    REQUIRE_FALSE(fs::exists(target / "Snapmaker_Orca_MCP_Plugin.conf"));
}

TEST_CASE("LegacyConfigMigration falls back to .bak and survives both corrupt", "[legacy_migration]")
{
    TempDir tmp("corrupt");
    const fs::path legacy = tmp.path / "Snapmaker_Orca";
    const fs::path target = tmp.path / "Snapmaker_Orca_MCP_Plugin";

    write_text(legacy / "user/default/filament/F.json", R"({"name":"F"})");
    write_text(legacy / "Snapmaker_Orca.conf", "{not valid json");
    write_text(legacy / "Snapmaker_Orca.conf.bak", R"({"app":{"language":"fr_FR","slicer_uuid":"x"}})");

    const auto res_bak = Slic3r::migrate_legacy_config_if_needed(
        target, "Snapmaker_Orca_MCP_Plugin", legacy, "Snapmaker_Orca");
    REQUIRE(res_bak.status == Slic3r::LegacyMigrationStatus::Partial);
    REQUIRE(res_bak.migrated_conf);
    REQUIRE(res_bak.copied_user_files == 1);
    const auto parsed = nlohmann::json::parse(read_text(target / "Snapmaker_Orca_MCP_Plugin.conf"));
    REQUIRE(parsed["app"]["language"] == "fr_FR");
    REQUIRE_FALSE(parsed["app"].contains("slicer_uuid"));

    // Both corrupt: still copies user/ without throwing.
    const fs::path target2 = tmp.path / "Snapmaker_Orca_Other";
    write_text(legacy / "Snapmaker_Orca.conf.bak", "also corrupt");
    const auto res_both = Slic3r::migrate_legacy_config_if_needed(
        target2, "Snapmaker_Orca_Other", legacy, "Snapmaker_Orca");
    REQUIRE(res_both.status == Slic3r::LegacyMigrationStatus::Partial);
    REQUIRE_FALSE(res_both.migrated_conf);
    REQUIRE(res_both.copied_user_files == 1);
    REQUIRE(fs::exists(target2 / "user/default/filament/F.json"));
}

TEST_CASE("LegacyConfigMigration maybe_migrate respects guards and non-ASCII paths", "[legacy_migration]")
{
    TempDir tmp("guards");
#if defined(SNAPMAKER_IS_VARIANT_BUILD) && SNAPMAKER_IS_VARIANT_BUILD
    constexpr auto expected_guard_status = Slic3r::LegacyMigrationStatus::SkippedRedefinedOrPortable;
#else
    constexpr auto expected_guard_status = Slic3r::LegacyMigrationStatus::SkippedSameKey;
#endif
#ifdef _WIN32
    const std::string guard_path = boost::nowide::narrow((tmp.path / "X").wstring());
#else
    const std::string guard_path = (tmp.path / "X").string();
#endif
    REQUIRE(Slic3r::maybe_migrate_legacy_config("", false, false).status == expected_guard_status);
    REQUIRE(Slic3r::maybe_migrate_legacy_config(guard_path, true, false).status == expected_guard_status);
    REQUIRE(Slic3r::maybe_migrate_legacy_config(guard_path, false, true).status == expected_guard_status);

    // Non-ASCII path and trailing separator normalization
#ifdef _WIN32
    const fs::path base = tmp.path / fs::path(L"\u7528\u6237\u76ee\u5f55");
#else
    const fs::path base = tmp.path / fs::path("\xe7\x94\xa8\xe6\x88\xb7\xe7\x9b\xae\xe5\xbd\x95");
#endif
    const fs::path legacy = base / "Snapmaker_Orca";
    const fs::path target = base / "Snapmaker_Orca_MCP_Plugin";
    write_text(legacy / "user/default/process/P.json", R"({"name":"P"})");
    write_text(legacy / "Snapmaker_Orca.conf", R"({"app":{"language":"zh_CN","slicer_uuid":"u"}})");

#ifdef _WIN32
    const fs::path target_with_sep = fs::path(target.wstring() + L"/").lexically_normal().parent_path();
#else
    const fs::path target_with_sep = fs::path(target.string() + "/").lexically_normal().parent_path();
#endif
    const auto res = Slic3r::migrate_legacy_config_if_needed(
        target_with_sep,
        "Snapmaker_Orca_MCP_Plugin",
        legacy,
        "Snapmaker_Orca");
    REQUIRE(res.status == Slic3r::LegacyMigrationStatus::Migrated);
    REQUIRE(res.copied_user_files == 1);
    REQUIRE(res.migrated_conf);
    REQUIRE(fs::exists(target / "user/default/process/P.json"));
    const auto parsed = nlohmann::json::parse(read_text(target / "Snapmaker_Orca_MCP_Plugin.conf"));
    REQUIRE(parsed["app"]["language"] == "zh_CN");
    REQUIRE_FALSE(parsed["app"].contains("slicer_uuid"));
}
