import acl


def main():
    ret = acl.init("")
    if ret != 0:
        print(f"ACL init failed, ret={ret}")
        return 1

    try:
        count, ret = acl.rt.get_device_count()
        if ret != 0:
            print(f"Get device count failed, ret={ret}")
            return 1
        print(f"Found {count} Ascend devices.")
        return 0 if count > 0 else 1
    finally:
        acl.finalize()


if __name__ == "__main__":
    raise SystemExit(main())
