//! The game's address: loopback only (the lead's ruling on review T1008, F2).
//!
//! CIG's client takes `host:port` or an `http://` / `https://` URI and sends the passphrase to
//! whatever it names. The game serves the stream on this PC only, so the bridge refuses, before any
//! connect, an address whose host is not `127.0.0.1`, `[::1]` or `localhost` (any letter case).
//! The forms taken: `<host>:<port>`, and the same after `http://` or `https://`; nothing before the
//! host (no `user@`) and nothing after the port (no path, query or fragment); the port 1 to 65535.
//! The refusal is a word of [`ADDR_REFUSALS`] and never prints the address.

/// The words of a refused `--addr`: a loopback-free host, or a text that is not `host:port`.
pub const ADDR_REFUSALS: [&str; 2] = ["addr-not-loopback", "addr-malformed"];

/// `Ok(())` for a loopback address of one of the forms above, else the word of the refusal.
pub fn check(addr: &str) -> Result<(), &'static str> {
    let rest = addr
        .strip_prefix("http://")
        .or_else(|| addr.strip_prefix("https://"))
        .unwrap_or(addr);
    if rest.is_empty() || rest.chars().any(|c| matches!(c, '/' | '?' | '#' | '@') || c.is_whitespace() || c.is_control()) {
        return Err("addr-malformed");
    }
    let Some((host, port)) = rest.rsplit_once(':') else {
        return Err("addr-malformed");
    };
    let port_ok = !port.is_empty() && port.len() <= 5 && port.bytes().all(|b| b.is_ascii_digit())
        && port.parse::<u32>().is_ok_and(|p| (1..=65535).contains(&p));
    if !port_ok {
        return Err("addr-malformed");
    }
    if host == "127.0.0.1" || host == "[::1]" || host.eq_ignore_ascii_case("localhost") {
        Ok(())
    } else if host.is_empty() {
        Err("addr-malformed")
    } else {
        Err("addr-not-loopback")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_loopback_host_with_a_port_is_taken() {
        for good in ["127.0.0.1:2942", "[::1]:2942", "localhost:2942", "LocalHost:1", "http://127.0.0.1:2942",
                     "https://localhost:65535", "http://[::1]:2942"] {
            assert_eq!(check(good), Ok(()), "{good}");
        }
        for far in ["10.0.0.5:2942", "192.168.1.2:2942", "example.com:2942", "127.0.0.2:2942", "0.0.0.0:2942",
                    "[::]:2942", "localhost.example.com:2942", "http://example.com:2942", "[::2]:2942",
                    "127.0.0.1.example:2942"] {
            assert_eq!(check(far), Err("addr-not-loopback"), "{far}");
        }
        for bad in ["", "127.0.0.1", "localhost", ":2942", "127.0.0.1:", "127.0.0.1:0", "127.0.0.1:65536",
                    "127.0.0.1:+29", "127.0.0.1:2942/x", "http://user@127.0.0.1:2942", concat!("127.0.0.1:2942", "@", "evil.example"),
                    "http://127.0.0.1:2942?q", "127.0.0.1 :2942", "::1:2942x", "ftp://127.0.0.1:2942"] {
            assert!(check(bad).is_err(), "{bad} was taken");
        }
        assert_eq!(check(concat!("127.0.0.1:2942", "@", "evil.example")), Err("addr-malformed"));
        assert_eq!(check("ftp://127.0.0.1:2942"), Err("addr-malformed"));
    }
}
