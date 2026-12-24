import CryptoKit
import Foundation
import Security

let service = "com.radninja.tackhammer.specialists.signing.v1"
let lookup: [String:Any] = [kSecClass as String:kSecClassGenericPassword,
    kSecAttrService as String:service, kSecAttrAccount as String:"release"]
var value: CFTypeRef?
let status = SecItemCopyMatching(lookup.merging([kSecReturnData as String:true]) { _,b in b } as CFDictionary,&value)
let key: Curve25519.Signing.PrivateKey
if status == errSecItemNotFound && CommandLine.arguments.dropFirst().first == "init" {
    key = Curve25519.Signing.PrivateKey()
    let row = lookup.merging([kSecValueData as String:key.rawRepresentation,
        kSecAttrAccessible as String:kSecAttrAccessibleWhenUnlockedThisDeviceOnly]) { _,b in b }
    guard SecItemAdd(row as CFDictionary,nil)==errSecSuccess else { exit(2) }
} else if status == errSecSuccess,let data=value as? Data {
    key = try Curve25519.Signing.PrivateKey(rawRepresentation:data)
} else { fputs("Release signing key unavailable.\n",stderr); exit(3) }
let pub=key.publicKey.rawRepresentation.base64EncodedString()
if CommandLine.arguments.count==3 && CommandLine.arguments[1]=="sign" {
    let bytes=try Data(contentsOf:URL(fileURLWithPath:CommandLine.arguments[2]))
    print(try key.signature(for:bytes).base64EncodedString())
} else {print(pub)}
