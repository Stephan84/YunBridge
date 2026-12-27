# This is free software, licensed under the GNU General Public License v2.

include $(TOPDIR)/rules.mk

PKG_NAME:=yunbridge
PKG_VERSION:=1.6.1
PKG_RELEASE:=3

PKG_LICENSE:=GPL-2.0-or-later

include $(INCLUDE_DIR)/package.mk

define Package/yunbridge
  SECTION:=utils
  CATEGORY:=Utilities
  TITLE:=Arduino Yun bridge
  URL:=https://github.com/Stephan84/YunBridge
  DEPENDS:=+python3-light +python3-openssl +ca-certificates +curl +coreutils-stty \
	+uhttpd +uhttpd-mod-ucode +ucode-mod-socket +ucode-mod-ubus +ucode-mod-uci
  PKGARCH:=all
endef

define Package/yunbridge/description
  Lets Linux and the sketch on an Arduino Yun talk to each other.
endef

define Package/yunbridge/conffiles
/etc/config/yunbridge
endef

define Build/Prepare
	$(INSTALL_DIR) $(PKG_BUILD_DIR)
	$(CP) ../../bridge/*.py $(PKG_BUILD_DIR)/
endef

define Build/Compile
endef

define Package/yunbridge/install
	$(INSTALL_DIR) $(1)/usr/lib/yunbridge
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/*.py $(1)/usr/lib/yunbridge/
	$(INSTALL_DATA) ./files/usr/lib/yunbridge/rest.uc $(1)/usr/lib/yunbridge/
	$(INSTALL_DIR) $(1)/usr/bin
	$(INSTALL_BIN) ./files/usr/bin/* $(1)/usr/bin/
	$(INSTALL_DIR) $(1)/etc/config
	$(INSTALL_CONF) ./files/etc/config/yunbridge $(1)/etc/config/
	$(INSTALL_DATA) ./files/etc/avrdude-yun.conf $(1)/etc/
	$(INSTALL_DIR) $(1)/etc/uci-defaults
	$(INSTALL_BIN) ./files/etc/uci-defaults/90-yunbridge $(1)/etc/uci-defaults/
endef

$(eval $(call BuildPackage,yunbridge))
