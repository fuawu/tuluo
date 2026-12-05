import pymysql

# Django 只接受 mysqlclient>=1.4.3，而 pymysql 自报版本是 1.1.x，
# 会被 Django 的版本检查直接拒掉。把版本号抬过门槛再注册成 MySQLdb，
# 这是社区通行做法，好处是不必在 Windows 上编译 C 扩展。
pymysql.version_info = (1, 4, 6, "final", 0)
pymysql.install_as_MySQLdb()