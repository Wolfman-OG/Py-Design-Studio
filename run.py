import sys

if __name__ == "__main__":
    if "--mcp-bridge" in sys.argv:          # AI tools start this; keep it light (no Qt)
        from pycode.mcp.bridge import main as bridge_main
        sys.exit(bridge_main(sys.argv[1:]))
    from pycode.app import main
    main()
