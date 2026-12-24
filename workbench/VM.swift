import Foundation
import Virtualization

@main
struct GuestRunner {
    @MainActor static func main() async {
        do {
            var arguments = Array(CommandLine.arguments.dropFirst())
            let network = arguments.last == "--network"
            if network { arguments.removeLast() }
            var shared: URL?
            let writable = (arguments.count == 5 || (arguments.count == 6 && arguments[3] == "--terminal"))
                && arguments[arguments.count-2] == "--approved-workspace"
            if writable || (arguments.count >= 5 && arguments[arguments.count-2] == "--share-readonly") {
                let path = arguments.removeLast()
                arguments.removeLast()
                let folder = URL(fileURLWithPath:path,isDirectory:true)
                guard !network, path.hasPrefix("/"), path != "/", path != NSHomeDirectory(),
                      let resolved = realpath(path,nil) else { throw CocoaError(.fileReadNoPermission) }
                defer { free(resolved) }
                guard String(cString:resolved) == path,
                      try folder.resourceValues(forKeys:[.isDirectoryKey]).isDirectory == true else {
                    throw CocoaError(.fileReadNoPermission)
                }
                if writable {
                    let values = try folder.resourceValues(forKeys:[.volumeIsLocalKey,.volumeURLKey])
                    guard values.volumeIsLocal == true, values.volume?.path != path,
                          !NSHomeDirectory().hasPrefix(path + "/") else {
                        throw CocoaError(.fileReadNoPermission)
                    }
                }
                shared = folder
            }
            let preview = arguments.count == 4 && arguments.last == "--preview" && !network && shared == nil
            let terminal = preview || (arguments.count == 4 && arguments.last == "--terminal")
            let parent = getppid()
            let build = preview || (arguments.count == 4 && arguments.last == "--build")
            let compact = arguments.count == 4 && arguments.last == "--verify-compact" && !network && shared == nil
            guard arguments.count == 3 || build || terminal || compact else { throw CocoaError(.fileReadInvalidFileName) }
            let boot = VZLinuxBootLoader(kernelURL: URL(fileURLWithPath: arguments[0]))
            boot.initialRamdiskURL = URL(fileURLWithPath: arguments[1])
            boot.commandLine = "console=hvc0 rdinit=/init quiet panic=1"
            let configuration = VZVirtualMachineConfiguration()
            configuration.bootLoader = boot
            configuration.cpuCount = build ? 2 : 1
            configuration.memorySize = (build ? 2048 : compact ? 256 : 384) * 1024 * 1024
            if network {
                let nic = VZVirtioNetworkDeviceConfiguration()
                nic.attachment = VZNATNetworkDeviceAttachment()
                configuration.networkDevices = [nic]
            }
            if let shared {
                guard !build else { throw CocoaError(.fileReadNoPermission) }
                let device = VZVirtioFileSystemDeviceConfiguration(tag:"tackhammer")
                device.share = VZSingleDirectoryShare(directory:VZSharedDirectory(url:shared, readOnly:!writable))
                configuration.directorySharingDevices = [device]
            }
            let serial = VZVirtioConsoleDeviceSerialPortConfiguration()
            let log = URL(fileURLWithPath: arguments[2])
            if terminal {
                serial.attachment = VZFileHandleSerialPortAttachment(fileHandleForReading: .standardInput, fileHandleForWriting: .standardOutput)
            } else {
                serial.attachment = try VZFileSerialPortAttachment(url: log, append: false)
            }
            configuration.serialPorts = [serial]
            try configuration.validate()
            let machine = VZVirtualMachine(configuration: configuration)
            try await machine.start()
            if terminal {
                while machine.state == .running && parent > 1 && getppid() == parent {
                    try await Task.sleep(for:.seconds(1))
                }
                if machine.canStop { try await machine.stop() }
                return
            }
            for _ in 0..<(build ? 900 : compact ? 600 : 150) {
                try await Task.sleep(for: .milliseconds(compact ? 50 : 200))
                let text = (try? String(contentsOf: log, encoding: .utf8)) ?? ""
                if text.contains("IMPULSE_GUEST_OK") || text.contains("IMPULSE_GUEST_FAILED") {
                    if machine.canStop { try await machine.stop() }
                    if text.contains("IMPULSE_GUEST_OK") { print("Apple VM completed."); return }
                    throw CocoaError(.fileReadCorruptFile)
                }
            }
            if machine.canStop { try await machine.stop() }
            throw CocoaError(.fileReadUnknown)
        } catch {
            FileHandle.standardError.write(Data((String(describing: error as NSError) + "\n").utf8))
            exit(1)
        }
    }
}
