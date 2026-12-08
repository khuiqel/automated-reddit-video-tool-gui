#include "arvt_helpers.h"
#include <cstring> //strncpy
#include <fstream>
#include <filesystem>
#include <algorithm> //std::replace, std::remove
#include <vector>
#include <utility>
#include <iostream>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <Windows.h>
#else
#include <thread> //maybe <spawn.h>
#include <cstdio> //popen()/pclose(), fgets()/fread()
#include "program_data.h" //findIdxOfAutoFileExplorerCmd()
#endif

namespace ARVT {

template <bool convert_UTF16_to_UTF8, int buf_size>
int readPipeIntoString(const char* cmd, std::vector<std::string>& lines) {
// Windows is special and demands using its API to not spawn a console window
#ifdef _WIN32

	//partially adapted from https://learn.microsoft.com/en-us/windows/win32/ProcThread/creating-a-child-process-with-redirected-input-and-output
	//and https://learn.microsoft.com/en-us/windows/win32/procthread/creating-processes

	// Pipe creation:

	HANDLE hRead, hWrite;
	SECURITY_ATTRIBUTES sa;
	sa.nLength = sizeof(SECURITY_ATTRIBUTES);
	sa.lpSecurityDescriptor = NULL;
	sa.bInheritHandle = TRUE;

	if (!CreatePipe(&hRead, &hWrite, &sa, 0)) {
		return 1;
	}
	// Not necessary to make the read handle not inheritable, but the example code does
	SetHandleInformation(hRead, HANDLE_FLAG_INHERIT, 0);

	// Process creation:

	PROCESS_INFORMATION pi;
	memset(&pi, 0, sizeof(pi));

	STARTUPINFO si;
	memset(&si, 0, sizeof(si));
	si.cb = sizeof(si);
	si.dwFlags = STARTF_USESTDHANDLES; // | STARTF_USESHOWWINDOW
	si.hStdOutput = hWrite;
	// si.hStdError = hWrite;
	si.hStdInput  = NULL;
	// si.wShowWindow = SW_HIDE; // unnecessary

	BOOL bSuccess = CreateProcess(
		NULL,
		(TCHAR*)cmd,
		NULL, NULL,
		TRUE,
		CREATE_NO_WINDOW,
		NULL, NULL,
		&si, &pi
	);

	CloseHandle(hWrite);
	if (!bSuccess) {
		CloseHandle(hRead);
		return 1;
	}

	const DWORD signal = WaitForSingleObject(pi.hProcess, 2000);
	if (signal == WAIT_TIMEOUT) {
		// Possible that the function didn't complete, just very unlikely
	}

	// Read from pipe:

	std::string cumulative_output = ""; // The pipe is read byte-by-byte so gotta parse it manually
	char buf[buf_size];
	DWORD bytesRead;
	while (true) {
		bSuccess = ReadFile(hRead, buf, buf_size, &bytesRead, NULL);
		if (!bSuccess || bytesRead == 0) {
			break;
		}

		if constexpr (convert_UTF16_to_UTF8) {
			static_assert(buf_size % 2 == 0);
			if (bytesRead % 2 != 0) [[unlikely]] {
				// UTF-16 conversion will fail, so exit without trying to recover
				bSuccess = false;
				break;
			}

			// Note that WideCharToMultiByte() uses different sizes for input and output:
			// Input (lpWideCharStr): UTF-16, characters
			// Output (lpMultiByteStr): UTF-8, bytes

			int bytes_needed = WideCharToMultiByte(
				CP_UTF8, 0,
				(LPCWCH)buf, bytesRead/2,
				NULL, 0,
				NULL, NULL
			);
			if (bytes_needed == 0) {
				bSuccess = false;
				break;
			}

			char converted_buf[buf_size];
			int bytes_written = WideCharToMultiByte(
				CP_UTF8, 0,
				(LPCWCH)buf, bytesRead/2,
				converted_buf, bytes_needed,
				NULL, NULL
			);
			if (bytes_written == 0) {
				bSuccess = false;
				break;
			}
			if (bytes_written != bytes_needed) [[unlikely]] {
				// This shouldn't be possible (unless WinAPI changed)
				std::cerr << "WideCharToMultiByte() bytes_needed and bytes_written don't match, that's very bad\n";
				bSuccess = false;
				break;
			}

			memcpy(buf, converted_buf, bytes_written);
			bytesRead = bytes_written;
		}

		cumulative_output += std::string_view(buf, bytesRead);

		// Split by newlines:
		size_t lf_pos = cumulative_output.find('\n');
		while (lf_pos != std::string::npos) {
			lines.push_back(cumulative_output.substr(0, lf_pos));
			cumulative_output = cumulative_output.substr(lf_pos+1);

			std::string& lastLine = lines[lines.size()-1];
			lastLine.erase(std::remove(lastLine.begin(), lastLine.end(), '\r'), lastLine.end());
			//lastLine.erase(std::remove(lastLine.begin(), lastLine.end(), '\n'), lastLine.end());

			lf_pos = cumulative_output.find('\n');
		}
	}
	if (bSuccess) {
		// Technically needed, but only if the program doesn't end its output with a newline
		// If there was an error, it's probably best to not append
		lines.push_back(cumulative_output);
	}

	DWORD exitCode;
	GetExitCodeProcess(pi.hProcess, &exitCode);

	CloseHandle(hRead);
	CloseHandle(pi.hThread);
	CloseHandle(pi.hProcess);

	// There's not really a need to get the exit code because it's done its job by now
	return (int)exitCode;

#else
// Version for normal OSes

	FILE* pipe = popen(cmd, "r");
	if (pipe == NULL) {
		return 1;
	}

	lines.push_back("");
	char buf[buf_size];
	while (fgets(buf, sizeof(buf), pipe) != NULL) { //reads until newline or EOF
		lines[lines.size()-1] += std::string(buf); //doesn't bother converting if convert_UTF16_to_UTF8 is enabled
		if (strlen(buf) > 0 && buf[strlen(buf)-1] == '\n') {
			std::string& lastLine = lines[lines.size()-1];
			lastLine.erase(std::remove(lastLine.begin(), lastLine.end(), '\r'), lastLine.end());
			lastLine.erase(std::remove(lastLine.begin(), lastLine.end(), '\n'), lastLine.end());
			lines.push_back("");
		}
	}

	pclose(pipe);
	return 0;

#endif
}
template int readPipeIntoString<false, 4096>(const char* cmd, std::vector<std::string>& lines);
template int readPipeIntoString<true, 4096>(const char* cmd, std::vector<std::string>& lines);

void CreateApplicationFoldersIfNeeded() {
	const auto create_dir = [] (const char* dir, size_t len) -> void {
		const std::string FOLDER = (dir[len-1] == '/') ? std::string(dir, len-1) : std::string(dir);
		std::error_code ec;
		if (!std::filesystem::exists(FOLDER, ec)) {
			std::filesystem::create_directory(FOLDER, ec);
		} else {
			if (!std::filesystem::is_directory(FOLDER, ec)) {
				std::cerr << "ERROR: \"" + FOLDER + "\" is not a folder!\n";
			}
		}
	};

	create_dir(DEFAULT_INPUT_COMMENTS, std::size(DEFAULT_INPUT_COMMENTS)-1);
	create_dir(DEFAULT_INPUT_SPLITS,   std::size(DEFAULT_INPUT_SPLITS)-1);
	create_dir(DEFAULT_TEST_IMAGES,    std::size(DEFAULT_TEST_IMAGES)-1);
	create_dir(DEFAULT_OUTPUT_SPEECH,  std::size(DEFAULT_OUTPUT_SPEECH)-1);
	create_dir(DEFAULT_VIDEO_SETTINGS, std::size(DEFAULT_VIDEO_SETTINGS)-1);
}

void copyEvaluatedFileName_toCommentSplitterPath(ProgramData& pdata) {
	strncpy(pdata.evaluated_input_file_name,     (pdata.get_input_comments_path() + inputFileName_toCommentSplitterName(pdata.the_file_input_name)).c_str(), std::size(pdata.evaluated_input_file_name));
}
void copyEvaluatedFileName_toCommentTestImagePath_Text(ProgramData& pdata) {
	strncpy(pdata.evaluated_input_split_1,       (pdata.get_input_splits_path()   + inputFileName_toCommentTestImageName_Text(pdata.the_file_input_name)).c_str(), std::size(pdata.evaluated_input_split_1));
}
void copyEvaluatedFileName_toCommentTestImagePath_Speech(ProgramData& pdata) {
	strncpy(pdata.evaluated_input_split_2,       (pdata.get_input_splits_path()   + inputFileName_toCommentTestImageName_Speech(pdata.the_file_input_name)).c_str(), std::size(pdata.evaluated_input_split_2));
}
void copyEvaluatedFileName_toCommentTestImagePath_TestImage(ProgramData& pdata, const ImageData& id) {
	strncpy(pdata.evaluated_test_image_path,     (pdata.get_test_images_path()    + inputFileName_toCommentTestImageName_TestImage(pdata.the_file_input_name, id.get_imageFormat().c_str())).c_str(), std::size(pdata.evaluated_test_image_path));
}
void copyEvaluatedFileName_toCommentToSpeechPath(ProgramData& pdata, const VideoData& vd) {
	strncpy(pdata.evaluated_output_speech_path,  (pdata.get_output_speech_path()  + inputFileName_toCommentToSpeechName(pdata.the_file_input_name, vd.get_videoContainer().c_str(), vd.audio_only_option_input)).c_str(), std::size(pdata.evaluated_output_speech_path));
}
void copyEvaluatedFileName_toVideoSettingsPath(ProgramData& pdata) {
	strncpy(pdata.evaluated_video_settings_path, (pdata.get_video_settings_path() + inputFileName_toVideoSettingsName(pdata.the_file_input_name)).c_str(), std::size(pdata.evaluated_video_settings_path));
}

std::string inputFileName_toCommentSplitterName(const char* name) {
	return std::string(name) + ".txt";
}
std::string inputFileName_toCommentTestImageName_Text(const char* name) {
	return std::string(name) + "_text.txt";
}
std::string inputFileName_toCommentTestImageName_Speech(const char* name) {
	return std::string(name) + "_speech.txt";
}
std::string inputFileName_toCommentTestImageName_TestImage(const char* name, const char* format) {
	return std::string(name) + "_image" + std::string(format);
}
std::string inputFileName_toCommentToSpeechName(const char* name, const char* container, bool audio_only) {
	if (audio_only) {
		return std::string(name) + "_$.wav";
	} else {
		return std::string(name) + "_$" + std::string(container);
	}
}
std::string inputFileName_toCommentToSpeechName_getFileExplorerName(const char* name, const char* container, bool audio_only) {
	std::string path = inputFileName_toCommentToSpeechName(name, container, audio_only);
	std::replace(path.begin(), path.end(), '$', '1');
	return path;
}
std::string inputFileName_toVideoSettingsName(const char* name) {
	return std::string(name) + ".ini";
}

// This was mostly copied from readPipeIntoString()
int system_helper(const char* command, char* output, size_t output_size, bool* wrote_output) {
	#ifdef _WIN32

	// Pipe creation:

	HANDLE hRead, hWrite;
	SECURITY_ATTRIBUTES sa;
	sa.nLength = sizeof(SECURITY_ATTRIBUTES);
	sa.lpSecurityDescriptor = NULL;
	sa.bInheritHandle = TRUE;

	if (!CreatePipe(&hRead, &hWrite, &sa, 0)) {
		if (wrote_output) { *wrote_output = false; }
		return 1;
	}
	// Not necessary to make the read handle not inheritable, but the example code does
	SetHandleInformation(hRead, HANDLE_FLAG_INHERIT, 0);

	// Process creation:

	PROCESS_INFORMATION pi;
	memset(&pi, 0, sizeof(pi));

	STARTUPINFO si;
	memset(&si, 0, sizeof(si));
	si.cb = sizeof(si);
	si.dwFlags = STARTF_USESTDHANDLES; // | STARTF_USESHOWWINDOW
	si.hStdOutput = hWrite;
	si.hStdError = GetStdHandle(STD_ERROR_HANDLE); // Pass stderr to the terminal
	si.hStdInput  = NULL;
	// si.wShowWindow = SW_HIDE; // unnecessary

	BOOL bSuccess = CreateProcess(
		NULL,
		(TCHAR*) command,
		NULL, NULL,
		TRUE,
		// I don't know why there must be a window created to pass along stderr... it shouldn't be like that
		si.hStdError == NULL ? CREATE_NO_WINDOW : 0,
		NULL, NULL,
		&si, &pi
	);

	CloseHandle(hWrite);
	if (!bSuccess) {
		CloseHandle(hRead);
		if (wrote_output) { *wrote_output = false; }
		return 1;
	}

	// Read from pipe:

	if (output && output_size > 0) {
		DWORD totalBytesRead = 0;
		DWORD bytesRead;
		while (totalBytesRead < output_size-1) {
			bSuccess = ReadFile(hRead, output + totalBytesRead, output_size-1 - totalBytesRead, &bytesRead, NULL);
			if (!bSuccess || bytesRead == 0) {
				break;
			}
			totalBytesRead += bytesRead;
		}
		output[totalBytesRead] = '\0';
	}

	// Drain output; Windows doesn't care if there's leftover bytes, but the pipe is still written to and has a finite buffer, so Python can hang trying to write
	DWORD bytesRead;
	do {
		// This is slower than fread() because FILE* has an internal buffer, but what can you do
		char c[512];
		bSuccess = ReadFile(hRead, c, std::size(c), &bytesRead, NULL);
	} while (!(!bSuccess || bytesRead == 0));

	WaitForSingleObject(pi.hProcess, INFINITE);
	DWORD exitCode;
	GetExitCodeProcess(pi.hProcess, &exitCode);

	CloseHandle(hRead);
	CloseHandle(pi.hProcess);
	CloseHandle(pi.hThread);

	if (output && output_size > 0 && wrote_output) { *wrote_output = true; }
	return (int)exitCode;

	#else

	// Create pipe:

	FILE* pipe = popen(command, "r");
	if (pipe == NULL) {
		return 1;
	}

	// Read from pipe:

	if (output && output_size > 0) {
		size_t totalBytesRead = 0;
		size_t bytesRead;
		while (totalBytesRead < output_size-1) {
			bytesRead = fread(output + totalBytesRead, 1, output_size-1 - totalBytesRead, pipe);
			if (bytesRead == 0) {
				break;
			}
			totalBytesRead += bytesRead;
		}
		output[totalBytesRead] = '\0';
	}

	// Drain output, otherwise the pipe is killed and the return code won't be 0
	char c;
	while (fread(&c, 1, 1, pipe)) {}

	int ret = pclose(pipe);
	return ret;

	#endif
}

int copyFileToCStr(const char* path, char* dest, int buf_size) {
	std::error_code ec;
	if (!std::filesystem::is_regular_file(path, ec)) {
		return 1;
	}

	std::ifstream input_file;
	input_file.open(path);
	if (!input_file) {
		//error
		return 1;
	}

	input_file.read(dest, buf_size-1);
	if (input_file.gcount() > 0) {
		//"success" (don't care if it couldn't read everything)
		dest[input_file.gcount()] = '\0';
		return 0;
	} else {
		//error
		return 1;
	}
}

int copy_file(const char* path, const char* newPath) {
	std::error_code ec;
	if (!std::filesystem::is_regular_file(path, ec)) {
		return 1;
	}

	if (std::filesystem::exists(newPath, ec)) {
		if (std::filesystem::is_regular_file(newPath, ec)) {
			return !std::filesystem::copy_file(path, newPath, std::filesystem::copy_options::overwrite_existing, ec);
		} else {
			return 1;
		}
	} else {
		if (ec) [[unlikely]] { return 1; }
		return !std::filesystem::copy_file(path, newPath, ec);
	}
}

int revealFileExplorer(const char* path, const ProgramData& pdata) {
	std::error_code ec;
	if (!std::filesystem::is_regular_file(path, ec)) {
		return 1;
	}

	#ifdef _WIN32

	std::string windows_stupid_backslash_requirement = std::string(path);
	std::replace(windows_stupid_backslash_requirement.begin(), windows_stupid_backslash_requirement.end(), '/', '\\');
	std::string command = "explorer /select, \"" + windows_stupid_backslash_requirement + "\"";
	//explorer.exe will always return 1: https://github.com/microsoft/WSL/issues/6565
	system_helper(command.c_str(), nullptr, 0, nullptr);
	return 0;
	(void)pdata;

	#else

	int cmd_idx = pdata.fileExplorerCmdArray_current;
	if (cmd_idx == 0) {
		cmd_idx = ProgramData::findIdxOfAutoFileExplorerCmd();
		if (cmd_idx < 0) {
			cmd_idx = 1; //xdg-open
		}
	}

	const std::string fileExplorerCmd = std::string(ProgramData::fileExplorerCmdArray_exe[cmd_idx]);
	if (cmd_idx == 0) [[unlikely]] {
		// Shouldn't happen due to above condition, but just in case:
		system_helper((fileExplorerCmd + " \"" + path + "\"").c_str(), nullptr, 0, nullptr);
		return 1;
	} else if (cmd_idx == 1) {
		// Open on the folder
		std::string temp_path = std::string(path);
		size_t pos = temp_path.find_last_of("/");
		temp_path = temp_path.substr(0, pos);
		return system_helper((fileExplorerCmd + " \"" + temp_path + "\"").c_str(), nullptr, 0, nullptr);
	} else {
		// On some distros/DEs/file managers, this is blocking, so do it on a new thread just in case
		std::string cmd = fileExplorerCmd + " \"" + path + "\"";
		std::thread t([cmd] { //just [=] works too
			ARVT::system_helper(cmd.c_str(), nullptr, 0, nullptr);
		});
		t.detach();
		return 0; //assume it worked
	}

	#endif
}

int revealFileExplorer_folderBackup(const char* path, const ProgramData& pdata) {
	std::error_code ec;
	if (std::filesystem::exists(path, ec)) {
		return revealFileExplorer(path, pdata);
	} else {
		if (ec) [[unlikely]] { return 1; }
		revealFileExplorer_folderOnly(path);
		return 1;
	}
}

int revealFileExplorer_folderOnly(const char* path) {
	std::string folderpath = std::string(path);
	size_t pos = folderpath.find_last_of('/');
	folderpath.erase(pos);

	std::error_code ec;
	if (!std::filesystem::is_directory(folderpath, ec)) {
		return 1;
	}

	//see revealFileExplorer() for comments

	#ifdef _WIN32

	std::string windows_stupid_backslash_requirement = std::string(folderpath);
	std::replace(windows_stupid_backslash_requirement.begin(), windows_stupid_backslash_requirement.end(), '/', '\\');
	std::string command = "explorer \"" + windows_stupid_backslash_requirement + "\""; //no /select
	system_helper(command.c_str(), nullptr, 0, nullptr);
	return 0;

	#else

	const std::string fileExplorerCmd = std::string(ProgramData::fileExplorerCmdArray_exe[1]); //xdg-open
	return system_helper((fileExplorerCmd + " \"" + folderpath + "\"").c_str(), nullptr, 0, nullptr);

	#endif
}

int getListOfOldFiles(const char* dir, int hourCount, std::vector<std::string>& deleteFileList, const char* const* extensions, size_t extensionCount) {
	std::error_code ec;
	if (!std::filesystem::is_directory(dir, ec)) {
		return 1;
	}

	auto nowTime = std::chrono::file_clock::now();
	for (const auto& file : std::filesystem::directory_iterator(dir, std::filesystem::directory_options::skip_permission_denied, ec)) {
		if (ec) [[unlikely]] {
			//some other error happened
			return 1;
		}
		if (!std::filesystem::is_regular_file(file, ec)) [[unlikely]] {
			continue;
		}

		bool validExtension;
		if (extensions == nullptr) {
			validExtension = true;
		} else {
			const auto ext = file.path().extension();
			size_t index = std::distance(extensions, std::find(extensions, extensions + extensionCount, ext));
			if (index != extensionCount) {
				validExtension = true;
			} else {
				validExtension = false;
			}
		}

		if (validExtension) {
			std::filesystem::file_time_type ftime = std::filesystem::last_write_time(file, ec);
			if (ec) [[unlikely]] { continue; }
			auto duration = nowTime - ftime;
			if (duration > std::chrono::hours(hourCount)) {
				deleteFileList.push_back(file.path().string());
			}
		}
	}
	return 0;
}

int deleteAllOldFiles(const std::vector<std::string>& fileList) {
	std::error_code ec;
	for (const auto& file : fileList) {
		if (std::filesystem::exists(file, ec)) [[likely]] {
			if (!std::filesystem::remove(file, ec)) [[unlikely]] {
				return 1;
			}
		}
	}
	return 0;
}



int call_comment_splitter(char* output, size_t output_size, bool* wrote_output, const ProgramData& pdata) {
	const std::string input_folder = pdata.get_input_comments_path();
	const std::string output_folder = pdata.get_input_splits_path();

	const std::string command = pdata.get_pythonCmd() + " ../scripts/comment_splitter.py" +
		" \"" + input_folder + "\"" +
		" \"" + inputFileName_toCommentSplitterName(pdata.the_file_input_name) + "\"" +
		" \"" + output_folder + "\"" +
		" \"" + inputFileName_toCommentTestImageName_Text(pdata.the_file_input_name) + "\"";

	#ifdef _WIN32
	if (command.size() > 4000) {
		std::cout << "Extremely long command for comment_splitter.py, possibly erroring\n";
	}
	#endif

	return system_helper(command.c_str(), output, output_size, wrote_output);
}

int call_comment_test_image(char* output, size_t output_size, bool* wrote_output, const ProgramData& pdata, const ImageData& idata) {
	const std::string input_folder = pdata.get_input_splits_path();
	const std::string output_folder = pdata.get_test_images_path();
	const std::string temp_folder = pdata.get_temporary_file_path();

	const std::string command = pdata.get_pythonCmd() + " ../scripts/comment_test_image.py" +
		" \"" + input_folder + "\"" +
		" \"" + inputFileName_toCommentTestImageName_Text(pdata.the_file_input_name) + "\"" +
		" \"" + output_folder + "\"" +
		" \"" + inputFileName_toCommentTestImageName_TestImage(pdata.the_file_input_name, idata.get_imageFormat().c_str()) + "\"" +
		(temp_folder.empty() ? "" : (" -temp \"" + temp_folder + "\"")) +

		" "   + idata.image_width_input +
		" "   + idata.image_height_input +
		" "   + idata.image_w_border_input +
		" "   + idata.image_h_border_input +
		" "   + idata.font_size_input +
		" \"" + idata.font_color_input + "\"" +
		" \"" + idata.background_color_input + "\"" +
		" "   + std::to_string(idata.paragraph_newline_v) +
		" "   + std::to_string(idata.paragraph_tabbed_start_input) +
		" \"" + idata.font_name + "\"" +
		" "   + std::to_string(idata.font_is_family_input) +
		" "   + idata.get_textAlignment() +
		" "   + std::to_string(idata.skip_lone_lf_input) +
		" "   + std::to_string(idata.replace_magick_escape_sequences);

	#ifdef _WIN32
	if (command.size() > 4000) {
		std::cout << "Extremely long command for comment_test_image.py, possibly erroring\n";
	}
	#endif

	return system_helper(command.c_str(), output, output_size, wrote_output);
}

int call_comment_to_speech(char* output, size_t output_size, bool* wrote_output, const ProgramData& pdata, const ImageData& idata, const AudioData& adata, const VideoData& vdata) {
	const std::string input_folder = pdata.get_input_splits_path();
	const std::string output_folder = pdata.get_output_speech_path();
	const std::string temp_folder = pdata.get_temporary_file_path();

	const std::string command = pdata.get_pythonCmd() + " ../scripts/comment_to_speech.py" +
		" \"" + input_folder + "\"" +
		" \"" + inputFileName_toCommentTestImageName_Text(pdata.the_file_input_name) + "\"" +
		(vdata.use_speech_text ? (" -s \"" + inputFileName_toCommentTestImageName_Speech(pdata.the_file_input_name) + "\"") : "") +
		" \"" + output_folder + "\"" +
		" \"" + inputFileName_toCommentToSpeechName(pdata.the_file_input_name, vdata.get_videoContainer().c_str(), vdata.audio_only_option_input) + "\"" +
		(temp_folder.empty() ? "" : (" -temp \"" + temp_folder + "\"")) +

		" "   + idata.image_width_input +
		" "   + idata.image_height_input +
		" "   + idata.image_w_border_input +
		" "   + idata.image_h_border_input +
		" "   + idata.font_size_input +
		" \"" + idata.font_color_input + "\"" +
		" \"" + idata.background_color_input + "\"" +
		" "   + std::to_string(idata.paragraph_newline_v) +
		" "   + std::to_string(idata.paragraph_tabbed_start_input) +
		" \"" + idata.font_name + "\"" +
		" "   + std::to_string(idata.font_is_family_input) +
		" "   + idata.get_textAlignment() +
		" "   + std::to_string(idata.skip_lone_lf_input) +
		" "   + std::to_string(idata.replace_magick_escape_sequences) +
		" "   + idata.get_imageFormat() +

		" -n \"_" + vdata.video_replacement_numbers_input + "\"" + //-n is required if there's no prepended underscore, because otherwise Python's argparse will treat something like "-3" as an argument and get confused; prefer an underscore regardless in case a future argparse version is pickier
		(vdata.audio_only_option_input ? " -a" : "") +

		" \"" + adata.get_speechEngine() + "\"" +
		" \"" + adata.get_voiceName() + "\"" +
		" \"" + adata.get_audioEncoder()->internalName + "\"" +
		" \"" + adata.get_audioPreset1_currentValue() + "\"" +
		" "   + adata.get_audioBitrate() +
		" \"" + vdata.get_videoEncoder()->internalName + "\"" +
		" \"" + vdata.get_videoPreset1_currentValue() + "\"" +
		" \"" + vdata.get_videoPreset2_currentValue() + "\"" +
		" \"" + vdata.pix_fmt_input + "\"" +

		" "   + vdata.get_videoCrf() +
		" "   + vdata.get_fps() +
		" "   + std::to_string(vdata.faststart_flag && vdata.get_faststart_available());

	#ifdef _WIN32
	if (command.size() > 4000) {
		std::cout << "Extremely long command for comment_to_speech.py, possibly erroring\n";
	}
	#endif

	return system_helper(command.c_str(), output, output_size, wrote_output);
}

} // namespace ARVT
