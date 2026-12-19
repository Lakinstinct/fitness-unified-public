// Reading native sources from a test, in a repository that does not carry them all.
//
// This merge ships an Android shell (mobile/android) and no iOS app, no Wear module, no website
// and no Node API. A suite that compares the web code against one of those sources cannot pass
// here, but it must not throw while the file is being collected either: that turns a skip into a
// crash. readOr answers '' for a file that is not there, readdirOr answers [], and has() is what a
// suite gates itself on, with the reason written beside it.
import { existsSync, readFileSync, readdirSync } from 'node:fs'

export const has = url => existsSync(url)
export const readOr = url => (existsSync(url) ? readFileSync(url, 'utf8') : '')
export const readdirOr = url => (existsSync(url) ? readdirSync(url) : [])
