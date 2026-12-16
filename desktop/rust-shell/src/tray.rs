//! Minimal StatusNotifier watcher, owned only in the isolated native trial.
//! GIO callbacks and tray state live on the GTK main context.
use super::*;
use std::collections::BTreeMap;
const NAME: &CStr = c"org.kde.StatusNotifierWatcher";
const PATH: &CStr = c"/StatusNotifierWatcher";
const DBUS: &CStr = c"org.freedesktop.DBus";
const DBUS_PATH: &CStr = c"/org/freedesktop/DBus";
const XML:&CStr=c"<node><interface name='org.kde.StatusNotifierWatcher'><method name='RegisterStatusNotifierItem'><arg type='s' direction='in'/></method><method name='RegisterStatusNotifierHost'><arg type='s' direction='in'/></method><property name='RegisteredStatusNotifierItems' type='as' access='read'/><property name='IsStatusNotifierHostRegistered' type='b' access='read'/><property name='ProtocolVersion' type='i' access='read'/><signal name='StatusNotifierItemRegistered'><arg type='s'/></signal><signal name='StatusNotifierItemUnregistered'><arg type='s'/></signal><signal name='StatusNotifierHostRegistered'/></interface></node>";
type Method = unsafe extern "C" fn(P, S, S, S, S, P, P, P);
type Property = unsafe extern "C" fn(P, S, S, S, S, *mut P, P) -> P;
type Signal = unsafe extern "C" fn(P, S, S, S, S, P, P);
#[repr(C)]
struct VTable {
    method: Option<Method>,
    property: Option<Property>,
    set: Option<unsafe extern "C" fn()>,
    padding: [usize; 8],
}
static VTABLE: VTable = VTable {
    method: Some(method),
    property: Some(property),
    set: None,
    padding: [0; 8],
};
#[link(name = "gio-2.0")]
unsafe extern "C" {
    fn g_bus_get_sync(kind: c_int, cancel: P, error: *mut P) -> P;
    fn g_dbus_is_name(name: S) -> c_int;
    fn g_dbus_node_info_new_for_xml(xml: S, error: *mut P) -> P;
    fn g_dbus_node_info_lookup_interface(info: P, name: S) -> P;
    fn g_dbus_node_info_unref(info: P);
    fn g_dbus_connection_register_object(
        bus: P,
        path: S,
        interface: P,
        vtable: *const VTable,
        data: P,
        destroy: Option<unsafe extern "C" fn(P)>,
        error: *mut P,
    ) -> c_uint;
    fn g_dbus_connection_unregister_object(bus: P, id: c_uint) -> c_int;
    fn g_dbus_connection_call_sync(
        bus: P,
        name: S,
        path: S,
        interface: S,
        method: S,
        args: P,
        reply_type: P,
        flags: c_int,
        timeout: c_int,
        cancel: P,
        error: *mut P,
    ) -> P;
    fn g_dbus_connection_call(
        bus: P,
        name: S,
        path: S,
        interface: S,
        method: S,
        args: P,
        reply_type: P,
        flags: c_int,
        timeout: c_int,
        cancel: P,
        cb: Option<unsafe extern "C" fn(P, P, P)>,
        data: P,
    );
    fn g_dbus_connection_signal_subscribe(
        bus: P,
        sender: S,
        interface: S,
        member: S,
        path: S,
        arg0: S,
        flags: c_int,
        cb: Signal,
        data: P,
        destroy: Option<unsafe extern "C" fn(P)>,
    ) -> c_uint;
    fn g_dbus_connection_signal_unsubscribe(bus: P, id: c_uint);
    fn g_dbus_connection_emit_signal(
        bus: P,
        dest: S,
        path: S,
        interface: S,
        signal: S,
        parameters: P,
        error: *mut P,
    ) -> c_int;
    fn g_dbus_method_invocation_return_value(invocation: P, value: P);
    fn g_dbus_method_invocation_return_dbus_error(invocation: P, name: S, msg: S);
}
#[link(name = "glib-2.0")]
unsafe extern "C" {
    fn g_variant_is_object_path(s: S) -> c_int;
    fn g_variant_new_string(s: S) -> P;
    fn g_variant_new_uint32(n: u32) -> P;
    fn g_variant_new_int32(n: i32) -> P;
    fn g_variant_new_boolean(n: c_int) -> P;
    fn g_variant_new_strv(values: *const S, n: isize) -> P;
    fn g_variant_new_tuple(values: *const P, n: usize) -> P;
    fn g_variant_get_child_value(v: P, i: usize) -> P;
    fn g_variant_get_string(v: P, len: *mut usize) -> S;
    fn g_variant_get_uint32(v: P) -> u32;
    fn g_variant_unref(v: P);
}
fn text(s: S) -> String {
    if s.is_null() {
        String::new()
    } else {
        unsafe { CStr::from_ptr(s) }.to_string_lossy().into_owned()
    }
}
fn child_string(v: P, i: usize) -> String {
    unsafe {
        let child = g_variant_get_child_value(v, i);
        let result = text(g_variant_get_string(child, ptr::null_mut()));
        g_variant_unref(child);
        result
    }
}
fn tuple(children: &[P]) -> P {
    unsafe { g_variant_new_tuple(children.as_ptr(), children.len()) }
}
fn vstr(value: &str) -> P {
    unsafe { g_variant_new_string(c(value).as_ptr()) }
}
fn call(bus: P, method: &CStr, args: P) -> P {
    unsafe {
        g_dbus_connection_call_sync(
            bus,
            DBUS.as_ptr(),
            DBUS_PATH.as_ptr(),
            DBUS.as_ptr(),
            method.as_ptr(),
            args,
            NIL,
            1,
            500,
            NIL,
            ptr::null_mut(),
        )
    }
}
fn owner(bus: P, name: &str) -> Option<String> {
    if name.starts_with(':') {
        return Some(name.into());
    }
    let v = call(bus, c"GetNameOwner", tuple(&[vstr(name)]));
    if v.is_null() {
        return None;
    }
    let result = child_string(v, 0);
    unsafe { g_variant_unref(v) };
    Some(result)
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Item {
    pub key: String,
    pub owner: String,
    pub path: String,
    service: String,
}
fn target(value: &str, sender: &str) -> Option<Item> {
    if value.is_empty() || value.len() > 255 {
        return None;
    }
    let (service, path) = if value.starts_with('/') {
        (sender, value.to_owned())
    } else if let Some((name, path)) = value.split_once('/') {
        (name, format!("/{path}"))
    } else {
        (value, "/StatusNotifierItem".into())
    };
    if unsafe { g_dbus_is_name(c(service).as_ptr()) } == 0
        || unsafe { g_variant_is_object_path(c(&path).as_ptr()) } == 0
    {
        return None;
    }
    Some(Item {
        key: format!("{service}{path}"),
        owner: sender.into(),
        path,
        service: service.into(),
    })
}
struct State {
    bus: P,
    items: BTreeMap<String, Item>,
    trace: bool,
}
impl State {
    fn signal(&self, name: &CStr, key: Option<&str>) {
        unsafe {
            g_dbus_connection_emit_signal(
                self.bus,
                ptr::null(),
                PATH.as_ptr(),
                NAME.as_ptr(),
                name.as_ptr(),
                key.map_or(NIL, |v| tuple(&[vstr(v)])),
                ptr::null_mut(),
            );
        }
    }
    fn changed(&self) {
        if self.trace {
            println!("RUST_TRAY_COUNT {}", self.items.len())
        }
    }
}
unsafe extern "C" fn method(
    _: P,
    sender: S,
    _: S,
    _: S,
    name: S,
    parameters: P,
    invocation: P,
    data: P,
) {
    unsafe {
        let state = &mut *data.cast::<State>();
        let sender = text(sender);
        let value = child_string(parameters, 0);
        let result = (|| {
            if text(name) == "RegisterStatusNotifierHost" {
                if g_dbus_is_name(c(&value).as_ptr()) == 0
                    || owner(state.bus, &value).as_deref() != Some(&sender)
                {
                    return Err("Host ownership mismatch");
                }
                return Ok(());
            }
            if text(name) != "RegisterStatusNotifierItem" {
                return Err("Unknown method");
            }
            let item = target(&value, &sender).ok_or("Invalid item address")?;
            if owner(state.bus, &item.service).as_deref() != Some(&sender) {
                return Err("Item ownership mismatch");
            }
            if !state.items.contains_key(&item.key) {
                if state.items.len() >= 32 {
                    return Err("Tray capacity reached");
                }
                let key = item.key.clone();
                state.items.insert(key.clone(), item);
                state.signal(c"StatusNotifierItemRegistered", Some(&key));
                state.changed();
            }
            Ok(())
        })();
        match result {
            Ok(()) => g_dbus_method_invocation_return_value(invocation, NIL),
            Err(e) => g_dbus_method_invocation_return_dbus_error(
                invocation,
                c"org.kde.StatusNotifierWatcher.Error.InvalidItem".as_ptr(),
                c(e).as_ptr(),
            ),
        }
    }
}
unsafe extern "C" fn property(_: P, _: S, _: S, _: S, name: S, _: *mut P, data: P) -> P {
    unsafe {
        let state = &*data.cast::<State>();
        match text(name).as_str() {
            "RegisteredStatusNotifierItems" => {
                let strings: Vec<_> = state.items.keys().map(|s| c(s)).collect();
                let ptrs: Vec<_> = strings.iter().map(|s| s.as_ptr()).collect();
                g_variant_new_strv(ptrs.as_ptr(), ptrs.len() as isize)
            }
            "IsStatusNotifierHostRegistered" => g_variant_new_boolean(1),
            "ProtocolVersion" => g_variant_new_int32(0),
            _ => NIL,
        }
    }
}
unsafe extern "C" fn changed(_: P, _: S, _: S, _: S, _: S, params: P, data: P) {
    unsafe {
        let state = &mut *data.cast::<State>();
        let name = child_string(params, 0);
        let old = child_string(params, 1);
        let new = child_string(params, 2);
        if old.is_empty() || old == new {
            return;
        }
        let removed: Vec<_> = state
            .items
            .values()
            .filter(|i| i.service == name || i.owner == name)
            .map(|i| i.key.clone())
            .collect();
        for key in &removed {
            state.items.remove(key);
            state.signal(c"StatusNotifierItemUnregistered", Some(key))
        }
        if !removed.is_empty() {
            state.changed()
        }
    }
}
pub struct Tray {
    state: Box<State>,
    info: P,
    reg: u32,
    sub: u32,
}
impl Tray {
    pub fn new(trace: bool) -> Option<Self> {
        unsafe {
            let bus = g_bus_get_sync(2, NIL, ptr::null_mut());
            if bus.is_null() {
                return None;
            }
            let reply = call(
                bus,
                c"RequestName",
                tuple(&[vstr(NAME.to_str().ok()?), g_variant_new_uint32(4)]),
            );
            if reply.is_null() {
                g_object_unref(bus);
                return None;
            }
            let child = g_variant_get_child_value(reply, 0);
            let own = g_variant_get_uint32(child) == 1;
            g_variant_unref(child);
            g_variant_unref(reply);
            if !own {
                g_object_unref(bus);
                return None;
            }
            let mut state = Box::new(State {
                bus,
                items: BTreeMap::new(),
                trace,
            });
            let info = g_dbus_node_info_new_for_xml(XML.as_ptr(), ptr::null_mut());
            let reg = if info.is_null() {
                0
            } else {
                g_dbus_connection_register_object(
                    bus,
                    PATH.as_ptr(),
                    g_dbus_node_info_lookup_interface(info, NAME.as_ptr()),
                    &VTABLE,
                    (&mut *state as *mut State).cast(),
                    None,
                    ptr::null_mut(),
                )
            };
            if reg == 0 {
                let v = call(bus, c"ReleaseName", tuple(&[vstr(NAME.to_str().ok()?)]));
                if !v.is_null() {
                    g_variant_unref(v)
                }
                if !info.is_null() {
                    g_dbus_node_info_unref(info)
                }
                g_object_unref(bus);
                return None;
            }
            let sub = g_dbus_connection_signal_subscribe(
                bus,
                DBUS.as_ptr(),
                DBUS.as_ptr(),
                c"NameOwnerChanged".as_ptr(),
                DBUS_PATH.as_ptr(),
                ptr::null(),
                0,
                changed,
                (&mut *state as *mut State).cast(),
                None,
            );
            state.signal(c"StatusNotifierHostRegistered", None);
            state.changed();
            Some(Self {
                state,
                info,
                reg,
                sub,
            })
        }
    }
    pub fn items(&self) -> Vec<Item> {
        self.state.items.values().cloned().collect()
    }
    pub fn activate(&self, key: &str, context: bool) {
        if let Some(item) = self.state.items.get(key) {
            unsafe {
                g_dbus_connection_call(
                    self.state.bus,
                    c(&item.owner).as_ptr(),
                    c(&item.path).as_ptr(),
                    c"org.kde.StatusNotifierItem".as_ptr(),
                    if context {
                        c"ContextMenu".as_ptr()
                    } else {
                        c"Activate".as_ptr()
                    },
                    tuple(&[g_variant_new_int32(0), g_variant_new_int32(0)]),
                    NIL,
                    1,
                    1000,
                    NIL,
                    None,
                    NIL,
                );
            }
        }
    }
}
impl Drop for Tray {
    fn drop(&mut self) {
        unsafe {
            let bus = self.state.bus;
            g_dbus_connection_signal_unsubscribe(bus, self.sub);
            g_dbus_connection_unregister_object(bus, self.reg);
            let result = call(
                bus,
                c"ReleaseName",
                tuple(&[vstr("org.kde.StatusNotifierWatcher")]),
            );
            if !result.is_null() {
                g_variant_unref(result)
            }
            g_dbus_node_info_unref(self.info);
            g_object_unref(bus);
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn item_address() {
        assert_eq!(target("/Fixture", ":1.2").unwrap().key, ":1.2/Fixture");
        assert_eq!(
            target("org.example.Item", ":1.2").unwrap().path,
            "/StatusNotifierItem"
        );
        assert!(target("bad name", ":1.2").is_none());
        assert!(target("/bad-path", ":1.2").is_none());
        assert!(target(&"x".repeat(256), ":1.2").is_none());
    }
}
