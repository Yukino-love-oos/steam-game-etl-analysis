package com.steamdw.config;

import com.steamdw.common.ReadWriteContext;
import org.springframework.jdbc.datasource.lookup.AbstractRoutingDataSource;

public class RoutingDataSource extends AbstractRoutingDataSource {

    private final boolean slaveAvailable;

    public RoutingDataSource(boolean slaveAvailable) {
        this.slaveAvailable = slaveAvailable;
    }

    @Override
    protected Object determineCurrentLookupKey() {
        return ReadWriteContext.isReadOnly() && slaveAvailable ? "slave" : "master";
    }
}
